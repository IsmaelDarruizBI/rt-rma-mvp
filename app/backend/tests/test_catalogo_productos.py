"""Catalogo de productos v2: reglas puras (DEC-AJ-51 a 54).

- compatibilidad: modelos aprobados, marca del equipo sin modelos, las
  pendientes no cuentan, solo los Repuestos se eligen;
- duplicados por diferencias de escritura;
- Clase de las categorias (fija, la de su padre) y de los productos
  (Categoria de la misma Clase; compatibilidad solo de Repuestos);
- auditoria del cambio de Clase.
"""

from datetime import datetime, timezone

import pytest

from app.domain.models import (
    CategoriaInsumo,
    ClaseProducto,
    Insumo,
    ModeloEquipo,
    RolUsuario,
    Usuario,
)
from app.services.clasificacion_insumos import (
    cambios_de_categoria,
    compatible,
    duplicado_de,
    es_universal,
    exigir_clase_y_categoria,
    insumos_compatibles,
    texto_comparable,
    validar_clasificacion,
)
from app.services.exceptions import PrecondicionInvalidaError
from app.services.operativa import cambios_de_insumo

FECHA = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
ADMIN = Usuario(id="ADMIN-001", nombre="Admin", rol=RolUsuario.ADMINISTRADOR)


def _producto(**datos) -> Insumo:
    return Insumo(
        **{
            "id": "INS-100",
            "codigo": "INS-100",
            "nombre": "Pieza",
            "stock_fisico": 0,
            **datos,
        }
    )


def _categoria(codigo, clase=ClaseProducto.REPUESTO, padre=None):
    return CategoriaInsumo(
        id=codigo, nombre=codigo, clase=clase, padre_id=padre
    )


MODELOS = [
    ModeloEquipo(id="MOD-0001", marca="Apple", modelo="iPhone 12"),
    ModeloEquipo(id="MOD-0002", marca="Apple", modelo="iPhone 12 Pro"),
    ModeloEquipo(id="MOD-0003", marca="Samsung", modelo="Galaxy A13"),
]


# --- Compatibilidad ----------------------------------------------------------


def test_con_modelos_solo_esos_y_sin_modelo_no():
    pieza = _producto(modelos_compatibles=("MOD-0001", "MOD-0002"))
    assert compatible(pieza, "MOD-0001")
    assert not compatible(pieza, "MOD-0003")
    assert not compatible(pieza, None, "Apple")


def test_marca_del_equipo_sin_modelos_sirve_para_toda_la_marca():
    pieza = _producto(marca_equipo="Samsung")
    assert not es_universal(pieza)
    assert compatible(pieza, "MOD-0003", "samsung ")
    assert compatible(pieza, None, "Samsung")
    assert not compatible(pieza, "MOD-0001", "Apple")
    assert not compatible(pieza, None, None)


def test_sin_modelos_ni_marca_es_universal():
    assert compatible(_producto(), "MOD-0003", "Samsung")
    assert compatible(_producto(), None, None)


def test_las_pendientes_no_cuentan_para_elegir():
    pieza = _producto(
        modelos_compatibles=("MOD-0001",), modelos_pendientes=("MOD-0002",)
    )
    assert not compatible(pieza, "MOD-0002", "Apple")


def test_solo_los_repuestos_se_eligen_como_pieza():
    repuesto = _producto(id="INS-1", codigo="INS-1")
    insumo = _producto(id="INS-2", codigo="INS-2", clase=ClaseProducto.INSUMO)
    herramienta = _producto(
        id="INS-3", codigo="INS-3", clase=ClaseProducto.HERRAMIENTA
    )
    assert insumos_compatibles(
        [repuesto, insumo, herramienta], "MOD-0001", marca="Apple"
    ) == [repuesto]


# --- Duplicados --------------------------------------------------------------


def test_texto_comparable_ignora_tildes_mayusculas_y_signos():
    assert texto_comparable("Batería iPhone 12/12 Pro") == texto_comparable(
        "bateria  IPHONE 12 12-pro"
    )
    assert texto_comparable("Módulo A13") != texto_comparable("Módulo A23")


def test_duplicado_por_clase_categoria_marca_nombre_y_caracteristicas():
    existente = _producto(
        id="INS-1", nombre="Batería iPhone 12", categoria_id="CAT-001"
    )
    igual = _producto(
        id="INS-2", nombre="bateria iphone 12", categoria_id="CAT-001"
    )
    otra_clase = igual.model_copy(
        update={"clase": ClaseProducto.INSUMO, "categoria_id": "CAT-002"}
    )
    otras = igual.model_copy(update={"variante": "Alta capacidad"})
    assert duplicado_de(igual, [existente]) == existente
    assert duplicado_de(otra_clase, [existente]) is None
    assert duplicado_de(otras, [existente]) is None
    assert duplicado_de(existente, [existente]) is None


# --- Clase de categorias y productos -----------------------------------------


def test_la_clase_de_una_categoria_es_fija_y_la_de_su_padre():
    padre = _categoria("CAT-001", ClaseProducto.INSUMO)
    with pytest.raises(PrecondicionInvalidaError, match="Clase de"):
        cambios_de_categoria(
            None,
            _categoria("CAT-002", ClaseProducto.REPUESTO, padre="CAT-001"),
            existentes=[padre],
            usuario=ADMIN,
            fecha=FECHA,
        )
    with pytest.raises(PrecondicionInvalidaError, match="no cambia de Clase"):
        cambios_de_categoria(
            padre,
            padre.model_copy(update={"clase": ClaseProducto.HERRAMIENTA}),
            existentes=[padre],
            usuario=ADMIN,
            fecha=FECHA,
        )
    # El mismo nombre puede repetirse en otra Clase.
    repuestos = _categoria("CAT-003", ClaseProducto.REPUESTO).model_copy(
        update={"nombre": "CAT-001"}
    )
    assert cambios_de_categoria(
        None, repuestos, existentes=[padre], usuario=ADMIN, fecha=FECHA
    )


def test_la_categoria_del_producto_es_de_su_clase():
    categorias = [_categoria("CAT-001", ClaseProducto.INSUMO)]
    with pytest.raises(PrecondicionInvalidaError, match="es de la clase"):
        validar_clasificacion(
            None,
            _producto(categoria_id="CAT-001"),
            categorias=categorias,
            fabricantes=[],
            modelos=[],
        )
    validar_clasificacion(
        None,
        _producto(categoria_id="CAT-001", clase=ClaseProducto.INSUMO),
        categorias=categorias,
        fabricantes=[],
        modelos=[],
    )
    with pytest.raises(
        PrecondicionInvalidaError, match="necesita una categoria"
    ):
        exigir_clase_y_categoria(_producto(clase=ClaseProducto.HERRAMIENTA))


def test_compatibilidad_solo_de_repuestos_y_de_la_marca():
    with pytest.raises(PrecondicionInvalidaError, match="solo los Repuestos"):
        validar_clasificacion(
            None,
            _producto(clase=ClaseProducto.INSUMO, marca_equipo="Apple"),
            categorias=[],
            fabricantes=[],
            modelos=MODELOS,
        )
    with pytest.raises(PrecondicionInvalidaError, match="no son de la marca"):
        validar_clasificacion(
            None,
            _producto(marca_equipo="Apple", modelos_compatibles=("MOD-0003",)),
            categorias=[],
            fabricantes=[],
            modelos=MODELOS,
        )
    with pytest.raises(PrecondicionInvalidaError, match="no las dos"):
        validar_clasificacion(
            None,
            _producto(
                modelos_compatibles=("MOD-0001",),
                modelos_pendientes=("MOD-0001",),
            ),
            categorias=[],
            fabricantes=[],
            modelos=MODELOS,
        )
    with pytest.raises(PrecondicionInvalidaError, match="No existen"):
        validar_clasificacion(
            None,
            _producto(modelos_pendientes=("MOD-9999",)),
            categorias=[],
            fabricantes=[],
            modelos=MODELOS,
        )


def test_el_cambio_de_clase_se_audita_con_actor_y_valores():
    anterior = _producto(
        categoria_id="CAT-001", modelos_compatibles=("MOD-0001",)
    )
    nuevo = anterior.model_copy(
        update={
            "clase": ClaseProducto.INSUMO,
            "categoria_id": "CAT-002",
            "modelos_compatibles": (),
        }
    )
    cambios = {
        c.campo: (c.valor_anterior, c.valor_nuevo, c.usuario_id)
        for c in cambios_de_insumo(anterior, nuevo, usuario=ADMIN, fecha=FECHA)
    }
    assert cambios["clase"] == ("REPUESTO", "INSUMO", ADMIN.id)
    assert cambios["categoria"] == ("CAT-001", "CAT-002", ADMIN.id)
    assert cambios["compatibilidad"] == ("MOD-0001", None, ADMIN.id)
