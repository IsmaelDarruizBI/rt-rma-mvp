"""Tipos de Reparacion heredados (sin Categoria) para las pruebas.

DEC-AJ-45: la aplicacion ya no crea Tipos sueltos y la base los rechaza
(trigger ``tipo_reparacion_exige_categoria``). Las pruebas que necesitan un
Tipo ANTERIOR (precios por modelo, importaciones, garantias, depuracion de
heredados) lo insertan como lo dejaria una base anterior: dentro de una
transaccion marcada con ``rma.tipo_sin_categoria = datos_anteriores``.
Solo pruebas: escribe con el usuario administrador de la base local.
"""

from decimal import Decimal

MARCA = (
    "select set_config('rma.tipo_sin_categoria', 'datos_anteriores', true)"
)
# Para una conexion en autocommit: vale hasta el fin de la sesion.
MARCA_SESION = (
    "select set_config('rma.tipo_sin_categoria', 'datos_anteriores', false)"
)


SIN_CATEGORIA = "TIPO_SIN_CATEGORIA"


def variante(url: str, codigo: str = "APPLE") -> str:
    """Una Variante del catalogo (la crea la carga; las pruebas que no la
    corren la agregan asi) para crear Tipos dentro de su Categoria."""
    import psycopg

    alcance = "APPLE" if codigo.startswith("APPLE") else "OTRAS_MARCAS"
    with psycopg.connect(url) as conexion:
        conexion.execute(
            "insert into rma.variante_reparacion"
            " (codigo, nombre, alcance_marca, posicion)"
            " values (%s, %s, %s, 1) on conflict do nothing",
            (codigo, codigo.replace("_", "-").title(), alcance),
        )
    return codigo


def tipo_heredado(
    url: str,
    codigo: str,
    nombre: str,
    *,
    precio: str | Decimal = "1",
    puntaje: int = 5,
    garantia_dias: int = 90,
    garantia_con_checkin: int = 90,
    garantia_sin_checkin: int = 30,
    precio_por_modelo: bool = False,
    politica_garantia_rma: str | None = None,
    activo: bool = True,
) -> str:
    """Inserta el Tipo y devuelve su codigo."""
    import psycopg

    with psycopg.connect(url) as conexion:
        conexion.execute(MARCA)
        conexion.execute(
            "insert into rma.tipo_reparacion (codigo, nombre, precio, puntaje,"
            " garantia_dias, garantia_con_checkin, garantia_sin_checkin,"
            " precio_por_modelo, politica_garantia_rma, activo)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                codigo,
                nombre,
                Decimal(str(precio)),
                puntaje,
                garantia_dias,
                garantia_con_checkin,
                garantia_sin_checkin,
                precio_por_modelo,
                politica_garantia_rma,
                activo,
            ),
        )
    return codigo
