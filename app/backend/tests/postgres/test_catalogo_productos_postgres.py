"""Catalogo de productos v2 sobre PostgreSQL (DEC-AJ-51 a 54).

Migracion ``20261203000100_catalogo_productos.sql`` y Configuracion →
Productos:

- aditiva: lo existente queda como REPUESTO, heredado, con sus categorias,
  compatibilidades (aprobadas), stock y movimientos sin cambios;
- Producto → Clase → Categoria: Clase y Categoria obligatorias en
  Productos, la Categoria de la misma Clase, Marca fabricante opcional, sin
  duplicados por diferencias de escritura;
- compatibilidades multiples, aprobadas y pendientes, solo de Repuestos;
- solo los Repuestos se preven, se piden como requisito, se eligen y se
  reservan; Insumos y Herramientas registran ingresos sin descuentos;
- cambio de Clase con historial (permitido, auditado), con una reserva
  activa (bloquea), con la pieza elegida en un trabajo sin empezar (se anula
  con RECLASIFICACION) y con insumos previstos (se quitan, auditado);
- permisos de los roles.
"""

import os
from decimal import Decimal

import pytest

pytest.importorskip("psycopg_pool")

import psycopg  # noqa: E402

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres.base_local import (  # noqa: E402
    VARIABLE,
    archivos_sql,
    borrar_base,
    crear_base,
    url_admin_local,
)
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
    IPHONE_8,
    IPHONE_11,
    _alta,
    _concilia,
    _elegir,
    _iniciar,
    _necesarios,
    _orden,
    _requisito,
    _stock,
    admin,
    api,
    armar,
    base,
    catalogo,
    corpus,
    plantilla,
)

__all__ = [
    "admin",
    "api",
    "armar",
    "base",
    "catalogo",
    "corpus",
    "plantilla",
]

IPHONE_X = "MOD-0002"


def _producto(cliente, usuario=f.ADMINISTRADOR, clave=None, **cuerpo):
    datos = {"usuario_id": usuario, **cuerpo}
    if clave is None:
        return cliente.post("/api/admin/products", json=datos)
    return cliente.put(f"/api/admin/products/{clave}", json=datos)


def _categoria(cliente, nombre, clase, padre_id=None) -> str:
    return _alta(
        cliente,
        "/api/admin/supply-categories",
        nombre=nombre,
        clase=clase,
        padre_id=padre_id,
    )["id"]


def _auditoria(url, clave):
    return _sql(
        url,
        """
        select campo, valor_anterior, valor_nuevo, u.codigo
          from rma.cambio_configuracion c
          join rma.usuario u on u.id = c.usuario_id
         where c.entidad = 'INSUMO' and c.clave = %s
         order by c.secuencia
        """,
        (clave,),
    )


@pytest.fixture
def clases(admin):
    """Una categoria de cada Clase."""
    _, cliente = admin
    return {
        "REPUESTO": _categoria(cliente, "Pantallas", "REPUESTO"),
        "INSUMO": _categoria(cliente, "Adhesivos", "INSUMO"),
        "HERRAMIENTA": _categoria(cliente, "Soldadura", "HERRAMIENTA"),
    }


# --- Migracion ---------------------------------------------------------------


def test_la_migracion_es_aditiva_y_marca_el_catalogo_heredado():
    """Sobre una base con datos anteriores (como el UAT): lo existente
    queda como REPUESTO y heredado, con sus compatibilidades aprobadas; el
    stock no cambia."""
    url = os.environ.get(VARIABLE)
    if not url:
        pytest.skip(f"{VARIABLE} no esta definida: sin PostgreSQL local.")
    admin = url_admin_local(url)
    migracion = next(
        a
        for a in archivos_sql()
        if a.name == "20261203000100_catalogo_productos.sql"
    )
    anteriores = [
        a
        for a in archivos_sql()
        if a.parent != migracion.parent or a.name < migracion.name
    ]
    url_base = crear_base(admin, anteriores)
    try:
        stock = _sql(
            url_base, "select clave, stock_fisico from rma.insumo order by 1"
        )
        assert stock
        with psycopg.connect(url_base, autocommit=True) as conexion:
            conexion.execute(migracion.read_text(encoding="utf-8"))
        assert _sql(
            url_base,
            "select clase, heredado, count(*) from rma.insumo group by 1, 2",
        ) == [("REPUESTO", True, len(stock))]
        assert (
            _sql(
                url_base,
                "select clave, stock_fisico from rma.insumo order by 1",
            )
            == stock
        )
        assert _sql(
            url_base,
            "select count(*) from rma.categoria_insumo "
            "where clase <> 'REPUESTO'",
        ) == [(0,)]
        assert _sql(
            url_base,
            "select count(*) from rma.insumo_compatibilidad "
            "where estado <> 'APROBADA'",
        ) == [(0,)]
        # Lo que se da de alta despues ya no es heredado.
        with psycopg.connect(url_base, autocommit=True) as conexion:
            conexion.execute(
                "insert into rma.insumo (codigo, nombre) "
                "values ('NUEVO-1', 'x')"
            )
        assert _sql(
            url_base,
            "select heredado from rma.insumo where codigo = 'NUEVO-1'",
        ) == [(False,)]
    finally:
        borrar_base(admin, url_base.rsplit("/", 1)[1])


# --- Producto → Clase → Categoria --------------------------------------------


def test_alta_de_las_tres_clases_con_su_categoria(admin, base, clases):
    _, cliente = admin
    creados = {}
    for clase, nombre, unidad in (
        ("REPUESTO", "Pantalla iPhone 11 OLED", "unidad"),
        ("INSUMO", "Adhesivo B-7000 15 ml", "ml"),
        ("HERRAMIENTA", "Estación de soldado 858D", None),
    ):
        guardado = f.ok(
            _producto(
                cliente,
                nombre=nombre,
                clase=clase,
                categoria_id=clases[clase],
                unidad=unidad,
            )
        )
        producto = guardado["producto"]
        assert (producto["clase"], producto["categoria_id"]) == (
            clase,
            clases[clase],
        )
        assert producto["heredado"] is False
        assert producto["fabricante_id"] is None  # Marca opcional
        creados[clase] = producto["id"]
    assert _sql(
        base,
        "select clave, clase, heredado from rma.insumo "
        "where clave = any(%s) order by clase",
        (list(creados.values()),),
    ) == sorted(
        [(c, k, False) for k, c in creados.items()], key=lambda x: x[1]
    )
    # La Clase por defecto no se audita en el alta; otra si.
    campos = {fila[0] for fila in _auditoria(base, creados["INSUMO"])}
    assert "clase" in campos
    campos = {fila[0] for fila in _auditoria(base, creados["REPUESTO"])}
    assert "clase" not in campos


def test_categoria_obligatoria_y_de_la_misma_clase(admin, base, clases):
    _, cliente = admin
    assert "categoria" in f.conflicto(
        _producto(cliente, nombre="Sin categoría", clase="INSUMO")
    )
    assert "es de la clase REPUESTO" in f.conflicto(
        _producto(
            cliente,
            nombre="Alcohol isopropílico",
            clase="INSUMO",
            categoria_id=clases["REPUESTO"],
        )
    )
    # Una subcategoria es de la Clase de su categoria.
    sub = _categoria(cliente, "Flux", "INSUMO", padre_id=clases["INSUMO"])
    assert f.conflicto(
        cliente.post(
            "/api/admin/supply-categories",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "Puntas",
                "clase": "REPUESTO",
                "padre_id": clases["HERRAMIENTA"],
            },
        )
    )
    # La base tambien lo exige.
    with pytest.raises(psycopg.errors.CheckViolation):
        with psycopg.connect(base, autocommit=True) as conexion:
            conexion.execute(
                "update rma.categoria_insumo set clase = 'REPUESTO' "
                "where codigo = %s",
                (sub,),
            )


def test_no_se_duplica_por_diferencias_de_escritura(admin, clases):
    _, cliente = admin
    f.ok(
        _producto(
            cliente,
            nombre="Batería iPhone 12/12 Pro",
            clase="REPUESTO",
            categoria_id=clases["REPUESTO"],
            caracteristicas="Alta capacidad",
        )
    )
    assert "Ya existe" in f.conflicto(
        _producto(
            cliente,
            nombre="bateria  IPHONE 12 12-pro",
            clase="REPUESTO",
            categoria_id=clases["REPUESTO"],
            caracteristicas="alta capacidad",
        )
    )


def test_edicion_completa_de_un_producto(admin, base, clases):
    _, cliente = admin
    fab = _alta(
        cliente, "/api/admin/supply-manufacturers", nombre="Ampsentrix"
    )["id"]
    clave = f.ok(
        _producto(
            cliente,
            nombre="Batería",
            clase="REPUESTO",
            categoria_id=clases["REPUESTO"],
        )
    )["producto"]["id"]
    editado = f.ok(
        _producto(
            cliente,
            clave=clave,
            nombre="Batería iPhone 11",
            clase="REPUESTO",
            categoria_id=clases["REPUESTO"],
            fabricante_id=fab,
            caracteristicas="3110 mAh",
            unidad="unidad",
            activo=False,
        )
    )["producto"]
    assert (
        editado["nombre"],
        editado["fabricante_id"],
        editado["variante"],
        editado["unidad"],
        editado["activo"],
    ) == ("Batería iPhone 11", fab, "3110 mAh", "unidad", False)
    assert {fila[0] for fila in _auditoria(base, clave)} >= {
        "nombre",
        "fabricante",
        "variante",
        "unidad",
        "activo",
    }


# --- Compatibilidades --------------------------------------------------------


def test_compatibilidades_multiples_aprobadas_y_pendientes(
    admin, base, clases
):
    _, cliente = admin
    producto = f.ok(
        _producto(
            cliente,
            nombre="Cámara trasera",
            clase="REPUESTO",
            categoria_id=clases["REPUESTO"],
            marca_equipo="Apple",
            modelos_compatibles=[IPHONE_8, IPHONE_11],
            modelos_pendientes=[IPHONE_X],
        )
    )["producto"]
    assert producto["modelos_compatibles"] == [IPHONE_8, IPHONE_11]
    assert producto["modelos_pendientes"] == [IPHONE_X]
    assert _sql(
        base,
        """
        select m.codigo, x.estado from rma.insumo_compatibilidad x
          join rma.insumo i on i.id = x.insumo_id
          join rma.modelo_equipo m on m.id = x.modelo_equipo_id
         where i.clave = %s order by m.codigo
        """,
        (producto["id"],),
    ) == [
        (IPHONE_8, "APROBADA"),
        (IPHONE_X, "PENDIENTE"),
        (IPHONE_11, "APROBADA"),
    ]
    filtrados = f.ok(cliente.get(f"/api/admin/products?modelo={IPHONE_X}"))
    assert [p["id"] for p in filtrados["productos"]] == [producto["id"]]
    # Aprobar la pendiente: pasa a aprobada, auditado.
    f.ok(
        _producto(
            cliente,
            clave=producto["id"],
            nombre="Cámara trasera",
            clase="REPUESTO",
            categoria_id=clases["REPUESTO"],
            marca_equipo="Apple",
            modelos_compatibles=[IPHONE_8, IPHONE_11, IPHONE_X],
        )
    )
    assert ("compatibilidad_pendiente", IPHONE_X, None, f.ADMINISTRADOR) in (
        _auditoria(base, producto["id"])
    )


def test_modelos_inexistentes_otra_marca_y_clase_no_repuesto(
    admin, base, clases
):
    _, cliente = admin
    assert "No existen los modelos MOD-9999" in f.conflicto(
        _producto(
            cliente,
            nombre="Flex",
            clase="REPUESTO",
            categoria_id=clases["REPUESTO"],
            modelos_compatibles=["MOD-9999"],
        )
    )
    assert "no son de la marca Samsung" in f.conflicto(
        _producto(
            cliente,
            nombre="Flex",
            clase="REPUESTO",
            categoria_id=clases["REPUESTO"],
            marca_equipo="Samsung",
            modelos_compatibles=[IPHONE_8],
        )
    )
    assert "solo los Repuestos" in f.conflicto(
        _producto(
            cliente,
            nombre="Pegamento",
            clase="INSUMO",
            categoria_id=clases["INSUMO"],
            modelos_compatibles=[IPHONE_8],
        )
    )
    insumo = f.ok(
        _producto(
            cliente,
            nombre="Pegamento",
            clase="INSUMO",
            categoria_id=clases["INSUMO"],
        )
    )["producto"]["id"]
    with pytest.raises(psycopg.errors.CheckViolation):
        with psycopg.connect(base, autocommit=True) as conexion:
            conexion.execute(
                """
                insert into rma.insumo_compatibilidad
                    (insumo_id, modelo_equipo_id)
                select i.id, m.id from rma.insumo i, rma.modelo_equipo m
                 where i.clave = %s and m.codigo = %s
                """,
                (insumo, IPHONE_8),
            )


# --- Reglas de stock ---------------------------------------------------------


def test_insumos_y_herramientas_entran_al_stock_sin_descuentos_por_detalle(
    admin, base, clases
):
    _, cliente = admin
    claves = {
        clase: f.ok(
            _producto(
                cliente,
                nombre=f"Producto {clase}",
                clase=clase,
                categoria_id=clases[clase],
            )
        )["producto"]["id"]
        for clase in ("INSUMO", "HERRAMIENTA")
    }
    for clase, clave in claves.items():
        f.ok(
            cliente.post(
                f"/api/inventory/{clave}/receipts",
                json={
                    "usuario_id": f.ADMINISTRADOR,
                    "cantidad": "3",
                    "motivo": "Compra inicial",
                    "referencia": f"REM-{clase}",
                },
            )
        )
        assert _sql(
            base,
            "select stock_fisico from rma.insumo where clave = %s",
            (clave,),
        ) == [(Decimal("3.000"),)]
        # No se preven en un Tipo ni se piden como requisito.
        assert "solo los Repuestos" in f.conflicto(
            _necesarios(cliente, f.BATERIA, [(clave, "1")], [])
        )
    assert "categoria de Repuestos" in f.conflicto(
        _necesarios(cliente, f.BATERIA, [], [(clases["INSUMO"], "1")])
    )


def test_la_base_no_reserva_un_insumo_para_un_detalle(catalogo, base):
    _, cliente, *_ = catalogo
    categoria = _categoria(cliente, "Adhesivos", "INSUMO")
    clave = f.ok(
        _producto(
            cliente, nombre="Adhesivo", clase="INSUMO", categoria_id=categoria
        )
    )["producto"]["id"]
    _stock(base, clave, 3)
    orden_id = _orden(cliente)
    with pytest.raises(psycopg.errors.CheckViolation):
        with psycopg.connect(base, autocommit=True) as conexion:
            conexion.execute(
                """
                insert into rma.movimiento_inventario
                    (tipo, insumo_id, cantidad, orden_id, detalle_id,
                     usuario_id, accion_id)
                select 'RESERVA', i.id, 1, o.id, d.id,
                       (select id from rma.usuario limit 1),
                       (select id from rma.accion_usuario limit 1)
                  from rma.insumo i, rma.orden o
                  join rma.detalle d on d.orden_id = o.id
                 where i.clave = %s and o.codigo = %s
                """,
                (clave, orden_id),
            )


# --- Cambio de Clase ---------------------------------------------------------


def _reclasificar(cliente, clave, clase, categoria, nombre, usuario=None):
    return _producto(
        cliente,
        usuario=usuario or f.ADMINISTRADOR,
        clave=clave,
        nombre=nombre,
        clase=clase,
        categoria_id=categoria,
    )


def test_cambio_de_clase_con_historial_conserva_id_y_movimientos(
    catalogo, base
):
    _, cliente, acme, beta, _ = catalogo
    insumos = _categoria(cliente, "Adhesivos", "INSUMO")
    orden_id = _orden(cliente)
    f.ok(_elegir(cliente, orden_id, beta))
    ejecucion = _iniciar(cliente, orden_id)
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/executions/{ejecucion}/complete",
            json={
                "usuario_id": f.TECNICO,
                "insumos_utilizados": [
                    {"insumo_id": beta, "cantidad": "1"},
                    {"insumo_id": f.INSUMO_BATERIA, "cantidad": "1"},
                ],
            },
        )
    )
    libro = _sql(
        base,
        "select m.codigo, m.tipo from rma.movimiento_inventario m "
        "join rma.insumo i on i.id = m.insumo_id where i.clave = %s "
        "order by m.codigo",
        (beta,),
    )
    assert {tipo for _, tipo in libro} == {"INGRESO", "RESERVA", "CONSUMO"}

    guardado = f.ok(
        _reclasificar(
            cliente, beta, "INSUMO", insumos, "Batería iPhone 8 Beta"
        )
    )

    assert guardado["producto"]["id"] == beta
    assert guardado["producto"]["clase"] == "INSUMO"
    assert guardado["producto"]["modelos_compatibles"] == []
    # El historial queda igual y la base sigue consistente.
    assert (
        _sql(
            base,
            "select m.codigo, m.tipo from rma.movimiento_inventario m "
            "join rma.insumo i on i.id = m.insumo_id where i.clave = %s "
            "order by m.codigo",
            (beta,),
        )
        == libro
    )
    assert _concilia(base)
    auditoria = _auditoria(base, beta)
    assert ("clase", "REPUESTO", "INSUMO", f.ADMINISTRADOR) in auditoria
    assert ("compatibilidad", IPHONE_8, None, f.ADMINISTRADOR) in auditoria
    # Las reglas nuevas rigen desde el cambio: ya no se elige como pieza.
    otra = _orden(cliente)
    assert f.conflicto(_elegir(cliente, otra, beta))
    # Acme queda como la unica compatible: se elige sola.
    assert _requisito(cliente, otra)["insumo_id"] == acme


def test_cambio_de_clase_con_una_reserva_activa_se_bloquea(catalogo, base):
    _, cliente, acme, _, _ = catalogo
    insumos = _categoria(cliente, "Adhesivos", "INSUMO")
    orden_id = _orden(cliente)
    f.ok(_elegir(cliente, orden_id, acme))
    _iniciar(cliente, orden_id)
    antes = _sql(
        base, "select clase from rma.insumo where clave = %s", (acme,)
    )

    mensaje = f.conflicto(
        _reclasificar(
            cliente, acme, "INSUMO", insumos, "Batería iPhone 8 Acme"
        )
    )

    assert "en ejecucion" in mensaje and orden_id in mensaje
    assert (
        _sql(base, "select clase from rma.insumo where clave = %s", (acme,))
        == antes
    )
    assert _concilia(base)


def test_cambio_de_clase_anula_la_pieza_de_un_trabajo_sin_empezar(
    catalogo, base
):
    _, cliente, acme, beta, _ = catalogo
    insumos = _categoria(cliente, "Adhesivos", "INSUMO")
    orden_id = _orden(cliente)
    f.ok(_elegir(cliente, orden_id, beta))

    guardado = f.ok(
        _reclasificar(
            cliente, beta, "INSUMO", insumos, "Batería iPhone 8 Beta"
        )
    )

    assert guardado["ordenes_revisadas"] == [orden_id]
    piezas = _sql(
        base,
        """
        select p.causa, i.clave from rma.detalle_pieza p
          join rma.detalle d on d.id = p.detalle_id
          join rma.orden o on o.id = d.orden_id
          left join rma.insumo i on i.id = p.insumo_id
         where o.codigo = %s order by p.posicion
        """,
        (orden_id,),
    )
    # Queda la unica compatible (acme) o, si no hay, sin pieza.
    assert piezas == [("ELECCION", beta), ("RECLASIFICACION", acme)]
    assert _concilia(base)


def test_cambio_de_clase_quita_al_producto_de_los_previstos(catalogo, base):
    _, cliente, *_ = catalogo
    insumos = _categoria(cliente, "Adhesivos", "INSUMO")
    universal = _alta(
        cliente,
        "/api/admin/supplies",
        nombre="Adhesivo de marco",
        categoria_id="CAT-001",
    )["id"]
    _stock(base, universal, 2)
    f.ok(
        _necesarios(
            cliente,
            f.BATERIA,
            [(f.INSUMO_BATERIA, "1"), (universal, "1")],
            [("CAT-001", "1")],
        )
    )

    guardado = f.ok(
        _reclasificar(
            cliente, universal, "INSUMO", insumos, "Adhesivo de marco"
        )
    )

    assert guardado["tipos_actualizados"] == [f.BATERIA]
    assert _sql(
        base,
        """
        select i.clave from rma.tipo_reparacion_insumo x
          join rma.tipo_reparacion t on t.id = x.tipo_reparacion_id
          join rma.insumo i on i.id = x.insumo_id
         where t.codigo = %s order by i.clave
        """,
        (f.BATERIA,),
    ) == [(f.INSUMO_BATERIA,)]
    assert (
        _sql(
            base,
            "select count(*) from rma.cambio_configuracion "
            "where entidad = 'TIPO_REPARACION' and clave = %s",
            (f.BATERIA,),
        )[0][0]
        >= 2
    )


# --- Permisos y consulta -----------------------------------------------------


def test_editar_productos_solo_con_permiso(admin, clases):
    _, cliente = admin
    clave = f.ok(
        _producto(
            cliente,
            nombre="Adhesivo",
            clase="INSUMO",
            categoria_id=clases["INSUMO"],
        )
    )["producto"]["id"]
    for usuario in (f.TECNICO, f.RECEPCION):
        respuesta = _producto(
            cliente,
            usuario=usuario,
            clave=clave,
            nombre="Adhesivo editado",
            clase="INSUMO",
            categoria_id=clases["INSUMO"],
        )
        assert respuesta.status_code in (403, 409), respuesta.text
    f.ok(
        _producto(
            cliente,
            clave=clave,
            nombre="Adhesivo editado",
            clase="INSUMO",
            categoria_id=clases["INSUMO"],
        )
    )


def test_la_tabla_filtra_por_clase_categoria_y_texto(admin, clases):
    _, cliente = admin
    for clase, nombre in (
        ("REPUESTO", "Pantalla OLED"),
        ("INSUMO", "Adhesivo B-7000"),
        ("HERRAMIENTA", "Soldador"),
    ):
        f.ok(
            _producto(
                cliente, nombre=nombre, clase=clase, categoria_id=clases[clase]
            )
        )
    por_clase = f.ok(cliente.get("/api/admin/products?clase=HERRAMIENTA"))
    assert [p["nombre"] for p in por_clase["productos"]] == ["Soldador"]
    por_categoria = f.ok(
        cliente.get(f"/api/admin/products?categoria={clases['INSUMO']}")
    )
    assert [p["nombre"] for p in por_categoria["productos"]] == [
        "Adhesivo B-7000"
    ]
    por_texto = f.ok(cliente.get("/api/admin/products?q=b-7000"))
    assert [p["nombre"] for p in por_texto["productos"]] == ["Adhesivo B-7000"]


# --- Ruta anterior /api/admin/supplies -------------------------------------


def test_la_ruta_anterior_no_crea_productos_incompletos(admin, base, clases):
    """Regresion: /api/admin/supplies aplica las reglas del catalogo v2
    (Clase y Categoria validas, sin duplicados). Solo un heredado que nunca
    tuvo categoria se puede seguir manteniendo."""
    _, cliente = admin

    def alta(**cuerpo):
        return cliente.post(
            "/api/admin/supplies",
            json={"usuario_id": f.ADMINISTRADOR, **cuerpo},
        )

    assert "necesita una categoria" in f.conflicto(
        alta(nombre="Sin categoría")
    )
    assert "es de la clase REPUESTO" in f.conflicto(
        alta(nombre="Alcohol", clase="INSUMO", categoria_id=clases["REPUESTO"])
    )
    insumo = f.ok(
        alta(nombre="Alcohol", clase="INSUMO", categoria_id=clases["INSUMO"])
    )
    assert (insumo["clase"], insumo["heredado"]) == ("INSUMO", False)
    assert "Ya existe" in f.conflicto(
        alta(nombre=" alcohol ", clase="INSUMO", categoria_id=clases["INSUMO"])
    )
    # Editar sin informar la categoria la conserva; quitarla no se puede.
    f.ok(
        cliente.put(
            f"/api/admin/supplies/{insumo['id']}",
            json={"usuario_id": f.ADMINISTRADOR, "nombre": "Alcohol 99%"},
        )
    )
    assert "necesita una categoria" in f.conflicto(
        cliente.put(
            f"/api/admin/supplies/{insumo['id']}",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "Alcohol 99%",
                "categoria_id": None,
            },
        )
    )
    # Un heredado sin categoria se sigue pudiendo mantener (desactivar).
    heredado = _sql(
        base,
        "select clave, nombre from rma.insumo "
        "where heredado and categoria_id is null order by clave limit 1",
    )
    if heredado:
        clave, nombre = heredado[0]
    else:
        clave, nombre = f.INSUMO_BATERIA, "Batería"
        with psycopg.connect(base, autocommit=True) as conexion:
            conexion.execute(
                "update rma.insumo set heredado = true, categoria_id = null "
                "where clave = %s",
                (clave,),
            )
    f.ok(
        cliente.put(
            f"/api/admin/supplies/{clave}",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": nombre,
                "activo": False,
            },
        )
    )
    # El alta por la ruta anterior quedo completa en la base.
    assert _sql(
        base,
        "select i.clase, c.clase from rma.insumo i "
        "join rma.categoria_insumo c on c.id = i.categoria_id "
        "where i.clave = %s",
        (insumo["id"],),
    ) == [("INSUMO", "INSUMO")]
