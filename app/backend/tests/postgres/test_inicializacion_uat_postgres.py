# ruff: noqa: E501  (SQL largas)
"""DEC-AJ-44: inicializacion limpia de UAT 1 (scripts/inicializacion_uat.py).

Sobre PostgreSQL local descartable, con Ordenes, trabajos, reservas de stock,
Tipos heredados con su configuracion y Clientes:

- el cierre de claves foraneas desde ``rma.orden`` es el revisado;
- la vista previa hace todo y no escribe nada;
- aplicada: cero Ordenes y cero filas dependientes, Equipos de esas Ordenes
  eliminados, Clientes y lo demas conservado, stock en el libro, cero Tipos
  sin Categoria (salvo TR-OTROS), 17 Categorias, 22 combinaciones, 433
  compatibilidades y la compatibilidad general Multimarca; los codigos TR
  eliminados no se reutilizan; auditada;
- repetida, sin cambios (idempotente);
- despues se crean Ordenes nuevas y se agregan trabajos compatibles
  (Apple por modelo, Diagnostico Multimarca para un Samsung);
- rechazos: entorno no habilitado, ``rma_validacion``, huella distinta,
  cantidad de Ordenes no confirmada, usuario sin Administracion, una tabla
  dependiente nueva sin revisar y un heredado con historial ajeno.
"""

from decimal import Decimal

import pytest

pytest.importorskip("psycopg_pool")

from scripts import inicializacion_uat as ini  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_carga_entorno_postgres as tce  # noqa: E402
from tests.postgres import test_depuracion_tipos_postgres as tde  # noqa: E402
from tests.postgres.test_catalogo_reparaciones_postgres import (  # noqa: E402
    IPHONE_13,
    _crear,
    _tipo_de,
    _trabajo,
)
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402

pytestmark = pytest.mark.postgres

armar = tde.armar
base = tde.base
corpus = tde.corpus
plantilla = tde.plantilla
api = tde.api
admin = tde.admin

AUTORIZACION = "PRUEBA-DEC-AJ-44"
RESPALDO = "local/prueba-inicializacion"


def _entorno(url, **cambios):
    return tce._entorno(url, inicializacion=True, **cambios)


def _inicializar(url, entorno=None, **datos):
    return ini.inicializar(
        entorno or _entorno(url),
        url,
        usuario=datos.pop("usuario", f.ADMINISTRADOR),
        **datos,
    )


def _aplicar(url, previa, **datos):
    return _inicializar(
        url,
        aplicar=True,
        huella=previa["huella"],
        ordenes_descartables=previa["informe"]["ordenes"]["cantidad"],
        autorizacion=AUTORIZACION,
        respaldo=RESPALDO,
        **datos,
    )


def _conteos(url):
    return dict(
        _sql(
            url,
            "select c.relname, (xpath('/row/n/text()', query_to_xml("
            "format('select count(*) as n from rma.%%I', c.relname), false, true, '')))[1]::text::int"
            " from pg_class c join pg_namespace n on n.oid = c.relnamespace"
            " where n.nspname = 'rma' and c.relkind = 'r' order by 1",
        )
    )


def _stock(base, orden):
    """Un ingreso de stock (se conserva) y una reserva de la Orden (se
    elimina con ella), como los deja el uso del UAT."""
    _ejecutar(
        base,
        """
        with accion as (
          insert into rma.accion_usuario (proceso, operacion, resultado)
          values ('PRUEBA', 'STOCK', 'CONFIRMADA') returning id
        )
        insert into rma.movimiento_inventario (codigo, tipo, insumo_id, cantidad, motivo_texto, accion_id)
        select 'MOV-PRUEBA-INGRESO', 'INGRESO', i.id, 5, 'Stock inicial de la prueba', a.id
          from rma.insumo i, accion a where i.clave = %s
        """,
        (f.INSUMO_BATERIA,),
    )
    _ejecutar(
        base,
        """
        with accion as (
          insert into rma.accion_usuario (proceso, operacion, resultado, orden_id)
          select 'PRUEBA', 'RESERVA', 'CONFIRMADA', o.id from rma.orden o where o.codigo = %s
          returning id, orden_id
        )
        insert into rma.movimiento_inventario (codigo, tipo, insumo_id, cantidad, orden_id, detalle_id, accion_id)
        select 'MOV-PRUEBA-RESERVA', 'RESERVA', i.id, 2, a.orden_id, d.id, a.id
          from accion a join rma.detalle d on d.orden_id = a.orden_id,
               rma.insumo i
         where i.clave = %s
         limit 1
        """,
        (orden, f.INSUMO_BATERIA),
    )


def _uso(admin, base):
    """Dos Ordenes con trabajos, stock reservado para una y un heredado con
    su configuracion propia."""
    tde._otros(base)
    ordenes = [f.definida(admin), f.definida(admin)]
    _stock(base, ordenes[0])
    tde._heredado(admin, base)
    return ordenes


def test_el_cierre_de_las_ordenes_es_el_revisado(base):
    import psycopg

    with psycopg.connect(base) as cx:
        claves = ini.claves_foraneas(cx)
    assert ini.cierre(claves, "orden") == ini.TABLAS_DEPENDIENTES
    # Se puede borrar en orden (sin ciclos) y las Ordenes van despues de
    # todo lo que las referencia.
    orden = ini.orden_de_borrado(set(ini.TABLAS_DEPENDIENTES) | {"equipo"}, claves)
    assert orden.index("detalle_version") < orden.index("detalle") < orden.index("orden") < orden.index("equipo")


def test_vista_previa_aplicacion_e_idempotencia(admin, base):
    ordenes = _uso(admin, base)
    heredados = [c for (c,) in _sql(base, "select codigo from rma.v_tipo_reparacion_sin_categoria order by 1")]
    assert tde.HEREDADO in heredados and "TR-OTROS" not in heredados
    antes = _conteos(base)
    modelos = _sql(base, "select id::text, codigo from rma.modelo_equipo order by codigo")
    clientes = _sql(base, "select codigo from rma.cliente order by codigo")
    maximo_tr = _sql(base, "select max(substr(codigo, 4)::int) from rma.tipo_reparacion where codigo ~ '^TR-[0-9]+$'")[0][0]

    previa = _inicializar(base)
    informe = previa["informe"]
    assert previa["aplicada"] is False and previa["aplicable"] is True
    assert informe["ordenes"] == {"cantidad": 2, "codigos": sorted(ordenes)}
    assert informe["eliminadas"]["orden"] == 2
    assert informe["eliminadas"]["equipo"] >= 1
    assert informe["eliminadas"]["movimiento_inventario"] >= 1  # las reservas
    assert {d["codigo"] for d in informe["tipos_heredados"]} == set(heredados)
    assert {d["estado"] for d in informe["tipos_heredados"]} == {"ELIMINABLE"}
    catalogo = informe["catalogo"]["vista_previa"]
    assert catalogo["clases"]["nuevas"] == 17
    assert catalogo["tipos_variante"]["nuevas"] == 22
    assert catalogo["compatibilidades"]["nuevas"] == 433
    assert catalogo["compatibilidad_general"]["nuevas"] == 2
    assert catalogo["vinculos"] == []
    # El ingreso se conserva; la reserva de la Orden, no.
    assert informe["eliminadas"]["accion_usuario"] >= 1
    assert informe["quedan"]["movimiento_inventario"] >= 1
    assert informe["stock"] and all(
        Decimal(s["despues"][0]) == Decimal(s["antes"][0])
        and Decimal(s["despues"][1]) == 0
        for s in informe["stock"]
    )
    # La vista previa no escribio nada.
    assert _conteos(base) == antes

    aplicada = _aplicar(base, previa)
    assert aplicada["aplicada"] is True
    assert aplicada["verificacion"]["correcta"], aplicada["verificacion"]
    assert aplicada["repeticion_sin_cambios"] is True

    despues = _conteos(base)
    for tabla in ini.TABLAS_DEPENDIENTES:
        # Mas la accion que audita la inicializacion.
        auditoria = 1 if tabla == "accion_usuario" else 0
        assert despues[tabla] == informe["quedan"][tabla] + auditoria, tabla
    assert despues["orden"] == 0 and despues["equipo"] == 0
    assert _sql(base, "select count(*) from rma.v_tipo_reparacion_sin_categoria") == [(0,)]
    assert _sql(base, "select codigo from rma.tipo_reparacion where clase_reparacion_id is null") == [("TR-OTROS",)]
    assert _sql(
        base,
        "select (select count(*) from rma.clase_reparacion), (select count(*) from rma.variante_reparacion),"
        " (select count(*) from rma.tipo_reparacion where clase_reparacion_id is not null),"
        " (select count(*) from rma.compatibilidad_reparacion where activo),"
        " (select count(*) from rma.tipo_reparacion where compatibilidad_general = 'MARCAS_NO_APPLE')",
    ) == [(17, 3, 22, 433, 2)]
    # Se conserva lo que no depende de las Ordenes.
    assert _sql(base, "select codigo from rma.cliente order by codigo") == clientes
    assert set(modelos) <= set(_sql(base, "select id::text, codigo from rma.modelo_equipo order by codigo"))
    for tabla in ("usuario", "usuario_rol", "insumo", "mesa_trabajo", "medio_pago", "permiso"):
        assert despues[tabla] == antes[tabla], tabla
    assert _sql(base, "select count(*) from rma.verificar_integridad()") == [(0,)]
    # Los codigos TR nuevos son posteriores: no reutilizan los eliminados.
    nuevos = [c for (c,) in _sql(base, "select codigo from rma.tipo_reparacion where clase_reparacion_id is not null")]
    assert informe["secuencia_tr"]["mayor_depurado"] == maximo_tr
    assert all(int(c[3:]) > maximo_tr for c in nuevos) and not set(nuevos) & set(heredados)
    # Auditoria: la accion de la inicializacion, cada depuracion y la carga.
    ((resumen, huella),) = _sql(
        base,
        "select respuesta, huella from rma.accion_usuario where operacion = %s",
        (ini.OPERACION,),
    )
    assert huella == previa["huella"] and resumen["autorizacion"] == AUTORIZACION
    assert resumen["respaldo"] == RESPALDO and resumen["tipos_depurados"] == heredados
    assert _sql(
        base,
        "select count(*) from rma.cambio_configuracion where entidad = 'TIPO_REPARACION'"
        " and campo = 'registro' and valor_nuevo like %s",
        (f"%{ini.OPERACION}%",),
    ) == [(len(heredados),)]
    ((ejecucion,),) = _sql(base, "select resumen -> 'ejecucion' from rma.carga_catalogo_reparaciones")
    assert ejecucion["huella_inicializacion"] == previa["huella"]

    # Repetida: sin cambios, sin otra auditoria.
    otra = _inicializar(base)
    assert otra["informe"]["sin_cambios"] is True
    repetida = _aplicar(base, otra)
    assert repetida["aplicada"] is False
    assert _sql(base, "select count(*) from rma.accion_usuario where operacion = %s", (ini.OPERACION,)) == [(1,)]

    # Ordenes nuevas con trabajos compatibles.
    iphone = _crear(admin, modelo_tecnico_id=IPHONE_13)
    f.ok(_trabajo(admin, iphone, _tipo_de(admin, "CR-001", "APPLE")["id"]))
    diagnostico = _tipo_de(admin, "CR-016", "MULTIMARCA")
    assert diagnostico["compatibilidad_general"] == "MARCAS_NO_APPLE"
    f.conflicto(_trabajo(admin, iphone, diagnostico["id"]), "TRABAJO_INCOMPATIBLE")
    samsung = f.ok(
        admin.post(
            "/api/admin/device-models",
            json={"usuario_id": f.ADMINISTRADOR, "marca": "Samsung", "modelo": "Galaxy A54"},
        )
    )
    con_modelo = _crear(admin, marca="Samsung", modelo="Galaxy A54", modelo_tecnico_id=samsung["id"])
    f.ok(_trabajo(admin, con_modelo, diagnostico["id"]))
    f.ok(_trabajo(admin, con_modelo, _tipo_de(admin, "CR-017", "MULTIMARCA")["id"]))
    sin_modelo = _crear(admin, marca="Motorola", modelo="G sin catalogar")
    f.ok(_trabajo(admin, sin_modelo, diagnostico["id"]))
    # Batería Multimarca no tiene la regla general: no para un modelo no Apple.
    f.conflicto(_trabajo(admin, con_modelo, _tipo_de(admin, "CR-001", "MULTIMARCA")["id"]), "TRABAJO_INCOMPATIBLE")


def test_rechazos_sin_escribir(admin, base):
    _uso(admin, base)
    antes = _conteos(base)
    with pytest.raises(ini.ce.Rechazo, match="no admite la inicialización"):
        _inicializar(base, entorno=tce._entorno(base))
    with pytest.raises(ini.ce.Rechazo, match="conserva sus Órdenes"):
        _inicializar(base, entorno=_entorno(base, base="rma_validacion"))
    with pytest.raises(ini.ce.Rechazo, match="no es de Administración"):
        _inicializar(base, usuario=f.RECEPCION)
    previa = _inicializar(base)
    with pytest.raises(ini.ce.Rechazo, match="exige --ordenes-descartables"):
        _inicializar(base, aplicar=True, huella=previa["huella"], autorizacion=AUTORIZACION, respaldo=RESPALDO)
    with pytest.raises(ini.ce.Rechazo, match="se confirmaron 5"):
        _inicializar(
            base, aplicar=True, huella=previa["huella"], ordenes_descartables=5,
            autorizacion=AUTORIZACION, respaldo=RESPALDO,
        )
    with pytest.raises(ini.ce.Rechazo, match="exige --respaldo"):
        _inicializar(base, aplicar=True, huella=previa["huella"], ordenes_descartables=2, autorizacion=AUTORIZACION)
    # Una Orden nueva despues de la vista previa cambia la huella.
    f.definida(admin)
    with pytest.raises(ini.ce.Rechazo, match="huella"):
        _inicializar(
            base, aplicar=True, huella=previa["huella"], ordenes_descartables=3,
            autorizacion=AUTORIZACION, respaldo=RESPALDO,
        )
    despues = _conteos(base)
    assert despues["orden"] == antes["orden"] + 1
    assert despues["tipo_reparacion"] == antes["tipo_reparacion"]
    assert despues["clase_reparacion"] == 0


def test_una_dependencia_sin_revisar_o_un_historial_ajeno_no_aplican_nada(admin, base):
    _uso(admin, base)
    _ejecutar(base, "create table rma.prueba_dependiente (orden_id uuid references rma.orden (id))")
    with pytest.raises(ini.ce.Rechazo, match="no son las revisadas"):
        _inicializar(base)
    _ejecutar(base, "drop table rma.prueba_dependiente")
    # Un heredado referenciado por algo que no es de una Orden: BLOQUEADO.
    _ejecutar(base, "create table rma.prueba_referencia (tipo_id uuid references rma.tipo_reparacion (id))")
    _ejecutar(
        base,
        "insert into rma.prueba_referencia select id from rma.tipo_reparacion where codigo = %s",
        (tde.HEREDADO,),
    )
    previa = _inicializar(base)
    assert previa["aplicable"] is False and previa["informe"]["bloqueados"] == [tde.HEREDADO]
    antes = _conteos(base)
    with pytest.raises(ini.ce.Rechazo, match="historial ajeno"):
        _aplicar(base, previa)
    assert _conteos(base) == antes


def test_clientes_de_prueba_aprobados(admin, base):
    ordenes = _uso(admin, base)
    ((cliente,),) = _sql(
        base,
        "select c.codigo from rma.orden o join rma.cliente c on c.id = o.cliente_id where o.codigo = %s",
        (ordenes[0],),
    )
    otros = [c for (c,) in _sql(base, "select codigo from rma.cliente where codigo <> %s order by 1", (cliente,))]
    with pytest.raises(ini.ce.Rechazo, match="inexistentes"):
        _inicializar(base, clientes_de_prueba=["CLI-NO-EXISTE"])
    previa = _inicializar(base, clientes_de_prueba=[cliente])
    assert previa["informe"]["eliminadas"]["cliente"] == 1
    aplicada = _aplicar(base, previa, clientes_de_prueba=[cliente])
    assert aplicada["verificacion"]["correcta"], aplicada["verificacion"]
    assert [c for (c,) in _sql(base, "select codigo from rma.cliente order by 1")] == otros


def test_el_inventario_de_solo_lectura_coincide_con_la_vista_previa(admin, base):
    """Lo que el inventario (READ ONLY, antes de migrar el UAT) dice que se
    eliminaria es exactamente lo que marca la vista previa real, y no
    escribe nada."""
    ordenes = _uso(admin, base)
    antes = _conteos(base)
    inventario = ini.inventario_uat1(tce._entorno(base), base)
    assert _conteos(base) == antes
    assert inventario["identidad"]["solo_lectura"] is True
    assert inventario["ordenes"] == sorted(ordenes)
    assert inventario["bloqueos"] == []
    assert inventario["dependientes_ausentes"] == []
    previa = _inicializar(base)["informe"]
    assert inventario["eliminar"] == {t: n for t, n in previa["eliminadas"].items() if n}
    for tabla in ini.TABLAS_DEPENDIENTES:
        assert inventario["conservar"][tabla] == previa["quedan"][tabla], tabla
    destinos = {t["codigo"]: t["destino"] for t in inventario["tipos"]}
    assert destinos[tde.HEREDADO] == "SE_ELIMINA"
    assert destinos["TR-OTROS"].startswith("SE_CONSERVA")
    eliminables = {c for c, d in destinos.items() if d == "SE_ELIMINA"}
    assert eliminables == {d["codigo"] for d in previa["tipos_heredados"]}
    assert inventario["insumos"]["movimientos_de_ordenes"] >= 1
    assert {u["codigo"] for u in inventario["usuarios"]} >= {f.ADMINISTRADOR, f.RECEPCION}
    # Sin copias de Productos RT, sin candidatos para B y D (pero con el
    # esquema nuevo, la consulta corre).
    assert inventario["candidatos_escenarios"] == {"b": [], "d": [], "total_b": 0, "total_d": 0}


# --- VAL-38 ------------------------------------------------------------------

DNI_CONSERVADO = "30111222"


def _alta_con_dni(admin, usuario=f.RECEPCION, cliente_id=None, nombre="Cliente Conservado"):
    """El mismo cuerpo que envia el formulario «Nueva orden»."""
    cliente = {"nombre_apellido": nombre, "telefono": "341-5550000", "dni": DNI_CONSERVADO}
    if cliente_id is not None:
        cliente["id"] = cliente_id
    return admin.post(
        "/api/orders",
        json={
            "usuario_id": usuario,
            "cliente": cliente,
            "equipo": {"marca": "Apple", "modelo": "iPhone 14", "falla_reportada": "No enciende."},
        },
    )


def test_val38_un_cliente_conservado_sin_ordenes_se_reconoce_por_su_dni(admin, base):
    """VAL-38: la inicializacion conserva los Clientes y elimina sus Ordenes.
    Antes, un alta con el DNI de un Cliente conservado no lo encontraba
    (solo se buscaba en las Ordenes), creaba otro Cliente y la base lo
    rechazaba: 409 «Otra operacion modifico la Orden…» (SQLSTATE 23505,
    documento_cliente_numero_unico)."""
    primera = f.ok(_alta_con_dni(admin))
    cliente_id = primera["cliente"]["id"]
    previa = _inicializar(base)
    aplicada = _aplicar(base, previa)
    assert aplicada["verificacion"]["correcta"], aplicada["verificacion"]
    assert _sql(base, "select count(*) from rma.orden") == [(0,)]
    assert _sql(
        base,
        "select count(*) from rma.documento_cliente where numero_normalizado = %s and vigente_hasta is null",
        (DNI_CONSERVADO,),
    ) == [(1,)]

    # «Buscar datos» lo encuentra, aunque no tenga Ordenes.
    busqueda = f.ok(admin.get("/api/clients/lookup", params={"dni": DNI_CONSERVADO, "usuario_id": f.RECEPCION}))
    assert busqueda["estado"] == "ENCONTRADO"
    (conocido,) = busqueda["conocidos"]
    assert (conocido["cliente_id"], conocido["ordenes"], conocido["ultima_orden_id"]) == (cliente_id, 0, None)

    # Sin usarla, un error claro (nunca el 23505 de concurrencia).
    sin_buscar = _alta_con_dni(admin)
    assert "Buscar datos" in f.conflicto(sin_buscar, "CLIENTE_EXISTENTE")

    # Usando el Cliente encontrado: varias Ordenes seguidas, de distintos
    # usuarios, con el mismo Cliente y un solo documento.
    f.ok(admin.put(
        "/api/admin/permissions/ORDEN_CREAR",
        json={"usuario_id": f.ADMINISTRADOR, "roles": ["RECEPCION", "COORDINADOR_RMA"]},
    ))
    ordenes = [
        f.ok(_alta_con_dni(admin, cliente_id=cliente_id)),
        f.ok(_alta_con_dni(admin, usuario=f.COORDINADOR, cliente_id=cliente_id, nombre="Cliente Conservado Corregido")),
        f.ok(_alta_con_dni(admin, cliente_id=cliente_id)),
    ]
    assert {o["cliente"]["id"] for o in ordenes} == {cliente_id}
    assert len({o["id"] for o in ordenes}) == 3
    assert _sql(base, "select count(*) from rma.cliente c join rma.documento_cliente d on d.cliente_id = c.id"
                      " where d.numero_normalizado = %s", (DNI_CONSERVADO,)) == [(1,)]
    assert _sql(base, "select count(*) from rma.verificar_integridad()") == [(0,)]
