"""VAL-41 (DEC-AJ-56): ensayo de la depuracion del catalogo heredado en una
base descartable.

Escenario (datos ficticios): todos los productos de la base marcados como
heredados y

- uno sin historial (se elimina, con su compatibilidad);
- uno con historial y stock cero, previsto en un Tipo (queda inactivo y
  fuera de los previstos);
- una pieza consumida en una Orden abierta (queda inactiva; la Orden no
  cambia);
- productos con stock, o elegidos en un trabajo sin consumir (requieren
  tratamiento: no se tocan).

Exige huella, autorizacion y respaldo; es todo o nada, verifica la
integridad, audita y es idempotente. Las Ordenes y su historial quedan
iguales (conteos de control).
"""

import psycopg
import pytest

pytest.importorskip("psycopg_pool")

from app.application.depuracion_productos import (  # noqa: E402
    DepuracionRechazada,
    depurar,
    inventario,
)
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres.sembrado import fijar_stock  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
    _alta,
    _elegir,
    _iniciar,
    _necesarios,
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

AUTORIZACION = "VAL-41 ensayo (ficticio)"
RESPALDO = "ensayo/local"


def _estados(informe) -> dict[str, str]:
    return {p["clave"]: p["estado"] for p in informe["productos"]}


@pytest.fixture
def escenario(catalogo, base):
    app, cliente, acme, beta, once = catalogo
    # Una pieza consumida en una Orden que sigue abierta.
    orden_consumo = _orden(cliente)
    f.ok(_elegir(cliente, orden_consumo, beta))
    ejecucion = _iniciar(cliente, orden_consumo)
    f.ok(
        cliente.post(
            f"/api/orders/{orden_consumo}/executions/{ejecucion}/complete",
            json={
                "usuario_id": f.TECNICO,
                "insumos_utilizados": [
                    {"insumo_id": beta, "cantidad": "1"},
                    {"insumo_id": f.INSUMO_BATERIA, "cantidad": "1"},
                ],
            },
        )
    )
    # Una pieza elegida en un trabajo que no empezo.
    orden_pendiente = _orden(cliente)
    f.ok(_elegir(cliente, orden_pendiente, acme))
    # Uno con historial y stock cero, previsto en un Tipo.
    previsto = _alta(
        cliente,
        "/api/admin/supplies",
        nombre="Adhesivo de marco heredado",
        categoria_id="CAT-001",
    )["id"]
    with psycopg.connect(base, autocommit=True) as conexion:
        fijar_stock(conexion, previsto, 1)
        fijar_stock(conexion, previsto, 0)
    f.ok(
        _necesarios(
            cliente,
            f.BATERIA,
            [(f.INSUMO_BATERIA, "1"), (previsto, "1")],
            [("CAT-001", "1")],
        )
    )
    # Uno sin historial, con compatibilidad.
    sin_uso = _alta(
        cliente,
        "/api/admin/supplies",
        nombre="Flex sin uso",
        categoria_id="CAT-001",
        modelos_compatibles=["MOD-0001"],
    )["id"]
    with psycopg.connect(base, autocommit=True) as conexion:
        conexion.execute("update rma.insumo set heredado = true")
    return {
        "acme": acme,
        "beta": beta,
        "once": once,
        "previsto": previsto,
        "sin_uso": sin_uso,
        "orden_consumo": orden_consumo,
        "orden_pendiente": orden_pendiente,
    }


def test_inventario_de_solo_lectura_con_su_clasificacion(escenario, base):
    with psycopg.connect(base, autocommit=True) as conexion:
        informe = inventario(conexion)
        assert inventario(conexion)["huella"] == informe["huella"]
    estados = _estados(informe)
    assert estados[escenario["sin_uso"]] == "ELIMINABLE"
    assert estados[escenario["previsto"]] == "CONSERVAR_INACTIVO"
    assert estados[escenario["beta"]] == "CONSERVAR_INACTIVO"
    assert (
        estados[escenario["acme"]] == "REQUIERE_TRATAMIENTO"
    )  # stock y pieza
    assert estados[escenario["once"]] == "REQUIERE_TRATAMIENTO"  # stock
    acme = next(
        p for p in informe["productos"] if p["clave"] == escenario["acme"]
    )
    assert any("pieza elegida" in t for t in acme["tratamiento"])
    beta = next(
        p for p in informe["productos"] if p["clave"] == escenario["beta"]
    )
    assert {
        "movimiento_inventario",
        "ejecucion_insumo",
        "detalle_pieza",
    } <= set(beta["historial"])
    assert informe["integridad"] == []
    assert {"productos", "categorias", "movimientos_por_tipo"} <= set(
        informe["resumen"]
    )


def test_depuracion_ensayada_todo_o_nada_auditada_e_idempotente(
    escenario, base
):
    with psycopg.connect(base, autocommit=True) as conexion:
        informe = inventario(conexion)
        control_antes = informe["control"]
        # Sin autorizacion, sin respaldo o con otra huella: nada.
        for kwargs in (
            {"autorizacion": "", "respaldo": RESPALDO},
            {"autorizacion": AUTORIZACION, "respaldo": ""},
        ):
            with pytest.raises(DepuracionRechazada):
                depurar(
                    conexion,
                    usuario=f.ADMINISTRADOR,
                    huella_autorizada=informe["huella"],
                    **kwargs,
                )
        with pytest.raises(DepuracionRechazada, match="huella"):
            depurar(
                conexion,
                usuario=f.ADMINISTRADOR,
                autorizacion=AUTORIZACION,
                respaldo=RESPALDO,
                huella_autorizada="0" * 64,
            )
        assert inventario(conexion)["huella"] == informe["huella"]

        resultado = depurar(
            conexion,
            usuario=f.ADMINISTRADOR,
            autorizacion=AUTORIZACION,
            respaldo=RESPALDO,
            huella_autorizada=informe["huella"],
        )

    assert resultado["aplicado"]["eliminado"] == [escenario["sin_uso"]]
    assert sorted(resultado["aplicado"]["conservado_inactivo"]) == sorted(
        [escenario["beta"], escenario["previsto"]]
    )
    assert {p["clave"] for p in resultado["sin_tocar"]} >= {
        escenario["acme"],
        escenario["once"],
    }
    # Las Ordenes y su historial no cambiaron.
    assert resultado["control"] == control_antes
    assert (
        _sql(
            base,
            "select clave from rma.insumo where clave = %s",
            (escenario["sin_uso"],),
        )
        == []
    )
    assert _sql(
        base,
        "select clave, activo from rma.insumo "
        "where clave = any(%s) order by 1",
        ([escenario["beta"], escenario["previsto"]],),
    ) == sorted([(escenario["beta"], False), (escenario["previsto"], False)])
    assert _sql(
        base,
        """
        select count(*) from rma.tipo_reparacion_insumo x
          join rma.insumo i on i.id = x.insumo_id where i.clave = %s
        """,
        (escenario["previsto"],),
    ) == [(0,)]
    # Los que requieren tratamiento quedaron como estaban.
    assert _sql(
        base,
        "select activo from rma.insumo where clave = %s",
        (escenario["acme"],),
    ) == [(True,)]
    # Auditado, con la autorizacion y el respaldo.
    auditoria = _sql(
        base,
        """
        select clave, campo, valor_nuevo from rma.cambio_configuracion
         where entidad = 'INSUMO' and valor_nuevo like %s order by secuencia
        """,
        ("%VAL-41%",),
    )
    assert (escenario["sin_uso"], "registro") in {
        (c, k) for c, k, _ in auditoria
    }
    assert all(RESPALDO in v for _, _, v in auditoria)
    assert _sql(base, "select * from rma.verificar_integridad()") == []

    # Idempotente: otro inventario y otra depuracion no cambian nada.
    with psycopg.connect(base, autocommit=True) as conexion:
        segundo = inventario(conexion)
        assert "ELIMINABLE" not in segundo["por_estado"]
        assert "CONSERVAR_INACTIVO" not in segundo["por_estado"]
        repetida = depurar(
            conexion,
            usuario=f.ADMINISTRADOR,
            autorizacion=AUTORIZACION,
            respaldo=RESPALDO,
            huella_autorizada=segundo["huella"],
        )
    assert repetida["aplicado"] == {}


def test_la_base_no_deja_depurar_lo_que_requiere_tratamiento(escenario, base):
    with pytest.raises(
        psycopg.errors.RestrictViolation, match="requiere tratamiento"
    ):
        with psycopg.connect(base, autocommit=True) as conexion:
            conexion.execute(
                "select rma.depurar_producto_heredado(%s, %s, %s)",
                (escenario["acme"], f.ADMINISTRADOR, AUTORIZACION),
            )
    with pytest.raises(psycopg.errors.RestrictViolation, match="no es del"):
        with psycopg.connect(base, autocommit=True) as conexion:
            conexion.execute(
                "update rma.insumo set heredado = false where clave = %s",
                (escenario["once"],),
            )
            conexion.execute(
                "select rma.depurar_producto_heredado(%s, %s, %s)",
                (escenario["once"], f.ADMINISTRADOR, AUTORIZACION),
            )
