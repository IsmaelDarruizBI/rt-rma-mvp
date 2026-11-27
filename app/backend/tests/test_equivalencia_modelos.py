# ruff: noqa: E501  (datos de prueba en una linea)
"""Regla unica de equivalencia de modelos y propuestas (DEC-AJ-35 y 36),
sin base: la aplicacion se prueba en
``tests/postgres/test_equivalencias_modelo_postgres.py``."""

from datetime import UTC, datetime

import pytest

from app.application.equivalencias_modelo import marca_de_origen, propuestas
from app.domain.models import (
    EstadoEquivalencia,
    MetodoResolucion,
    ModeloEquipo,
    OrigenProducto,
    RolUsuario,
    Usuario,
)
from app.services.configuracion import cambios_de_modelo
from app.services.equivalencia_modelos import resolver, tokens_modelo
from app.services.exceptions import PrecondicionInvalidaError

MAESTRO = [
    ModeloEquipo(id="MOD-0018", marca="Apple", modelo="iPhone 15"),
    ModeloEquipo(id="MOD-0019", marca="Apple", modelo="iPhone 15", variante="Plus"),
    ModeloEquipo(id="MOD-0020", marca="Apple", modelo="iPhone 15", variante="Pro"),
    ModeloEquipo(id="MOD-0021", marca="Apple", modelo="iPhone 15", variante="Pro Max"),
    ModeloEquipo(id="MOD-0022", marca="Apple", modelo="iPhone 16"),
    ModeloEquipo(id="MOD-0023", marca="Apple", modelo="iPhone 16e"),
    ModeloEquipo(id="MOD-0031", marca="Apple", modelo="iPhone SE 2020"),
    ModeloEquipo(id="MOD-0032", marca="Apple", modelo="iPhone SE 2022"),
    ModeloEquipo(id="MOD-0040", marca="Samsung", modelo="Galaxy A14 4G"),
    ModeloEquipo(id="MOD-0041", marca="Samsung", modelo="Galaxy A14 5G"),
    ModeloEquipo(id="MOD-0050", marca="Apple", modelo="iPhone 7", activo=False),
]
USUARIO = Usuario(
    id="ADMIN-001", nombre="Admin", rol=RolUsuario.ADMINISTRADOR, roles=(RolUsuario.ADMINISTRADOR,)
)
AHORA = datetime(2026, 11, 28, 12, tzinfo=UTC)


def test_formas_distintas_del_mismo_modelo():
    clave = tokens_modelo("Apple", "iPhone 15", "Pro")
    for texto in ("IPHONE 15 PRO", "iPhone 15 Pro", "Iphone 15Pro", "15 pro 256 GB"):
        assert tokens_modelo("Apple", texto) == clave, texto


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (("iPhone 15", None), ("iPhone 15", "Plus")),
        (("iPhone 15", "Pro"), ("iPhone 15", "Pro Max")),
        (("iPhone 16", None), ("iPhone 16e", None)),
        (("Galaxy A14 4G", None), ("Galaxy A14 5G", None)),
    ],
)
def test_modelos_distintos_no_se_confunden(a, b):
    assert tokens_modelo("Apple", *a) != tokens_modelo("Apple", *b)


def test_resolver_los_tres_casos():
    # A: un unico equivalente activo.
    unico = resolver("Apple", "iPhone 16", "E", MAESTRO)
    assert (unico.estado, unico.modelo_equipo_id) == (
        EstadoEquivalencia.APROBADA,
        "MOD-0023",
    )
    assert resolver("Apple", "iPhone 16", None, MAESTRO).modelo_equipo_id == "MOD-0022"
    # B: ambiguo, sin elegir.
    se = resolver("Apple", "iPhone SE", None, MAESTRO)
    assert (se.estado, se.modelo_equipo_id) == (EstadoEquivalencia.AMBIGUA, None)
    assert set(se.candidatos) == {"MOD-0031", "MOD-0032"}
    a14 = resolver("Samsung", "A14", None, MAESTRO)
    assert a14.estado is EstadoEquivalencia.AMBIGUA
    # C: inexistente, sin crear nada.
    nuevo = resolver("Apple", "iPhone 18", None, MAESTRO)
    assert (nuevo.estado, nuevo.candidatos) == (EstadoEquivalencia.PENDIENTE, ())
    # Un equivalente inactivo no se usa ni se reactiva.
    viejo = resolver("Apple", "iPhone 7", None, MAESTRO)
    assert (viejo.estado, viejo.candidatos) == (
        EstadoEquivalencia.PENDIENTE,
        ("MOD-0050",),
    )
    # Sin marca no se deduce nada.
    assert resolver(None, "iPhone 15", None, MAESTRO).estado is EstadoEquivalencia.PENDIENTE


def _origen(clave, modelo, variante=None, marca="Apple", copia="CATALOGO_VENTAS"):
    return OrigenProducto(
        clave_origen=clave,
        denominacion_original=f"{modelo} {variante or ''} 128gb black",
        marca=marca,
        modelo=modelo,
        variante=variante,
        valores_origen={"tp_number": modelo.split()[-1]},
        copia=copia,
    )


def test_propuestas_idempotentes_y_sin_pisar_lo_manual():
    origenes = [
        _origen("TP-1", "iPhone 15", "Pro"),
        _origen("TP-2", "iPhone 15", "Pro"),  # otro color o capacidad
        _origen("TP-3", "iPhone SE"),
    ]
    nuevas, reemplazadas, resumen = propuestas(
        origenes, MAESTRO, {}, usuario=USUARIO, fecha=AHORA
    )
    assert reemplazadas == []
    assert (resumen.nuevas, resumen.aprobadas, resumen.ambiguas) == (3, 2, 1)
    assert {n.modelo_equipo_id for n in nuevas[:2]} == {"MOD-0020"}
    vigentes = {n.clave_origen: n for n in nuevas}
    # Otra vez: nada nuevo.
    otra, _, resumen = propuestas(origenes, MAESTRO, vigentes, usuario=USUARIO, fecha=AHORA)
    assert (otra, resumen.sin_cambios) == ([], 3)
    # Una decision manual no se pisa; un cambio del maestro si actualiza.
    vigentes["TP-3"] = vigentes["TP-3"].model_copy(
        update={
            "estado": EstadoEquivalencia.APROBADA,
            "modelo_equipo_id": "MOD-0031",
            "metodo": MetodoResolucion.MANUAL,
        }
    )
    sin_15_pro = [m for m in MAESTRO if m.id != "MOD-0020"]
    otra, reemplazadas, resumen = propuestas(
        origenes, sin_15_pro, vigentes, usuario=USUARIO, fecha=AHORA
    )
    assert resumen.manuales_conservadas == 1
    assert {o.clave_origen for o in otra} == {"TP-1", "TP-2"}
    assert all(o.reemplaza_a for o in otra)
    assert len(reemplazadas) == 2


def test_la_marca_de_un_producto_rt_sale_de_su_categoria():
    rt = OrigenProducto(
        clave_origen="TP-9",
        denominacion_original="iPhone 12 Pro Max",
        modelo="iPhone 12 Pro Max",
        categoria="IPHONE",
        copia="PRODUCTOS_RT",
    )
    assert marca_de_origen(rt) == "Apple"
    assert marca_de_origen(rt.model_copy(update={"categoria": "OTRA"})) is None


def test_configuracion_no_da_de_alta_un_equivalente_escrito_de_otra_forma():
    nuevo = ModeloEquipo(id="MOD-0099", marca="apple", modelo="Iphone 15Pro")
    with pytest.raises(PrecondicionInvalidaError, match="MOD-0020"):
        cambios_de_modelo(None, nuevo, existentes=MAESTRO, usuario=USUARIO, fecha=AHORA)
    distinto = ModeloEquipo(id="MOD-0099", marca="Apple", modelo="iPhone 15 Ultra")
    assert cambios_de_modelo(None, distinto, existentes=MAESTRO, usuario=USUARIO, fecha=AHORA)
