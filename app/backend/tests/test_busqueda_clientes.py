"""Buscador de clientes y equipos (REQ013), persistencia JSON por la API.

``GET /api/clients/search?q=&usuario_id=``: por DNI (7-8 digitos), IMEI o
identificador provisional (14-16 digitos) o nombre (>= 3 caracteres, por
palabras, sin mayusculas ni acentos). Tope 20, el de Orden mas reciente
primero. Solo lee. Datos ficticios.

En JSON los Clientes solo existen en sus Ordenes: el Cliente registrado
sin Ordenes se prueba en ``tests/postgres/test_busqueda_clientes_postgres``.
"""

from types import SimpleNamespace

import pytest

from app.domain.busqueda_clientes import (
    CriterioBusqueda,
    clasificar_busqueda,
    normalizar_texto,
)
from app.domain.models import EstadoWorkflow, RolUsuario
from app.services import permisos
from tests.fixtures.api_salidas import (
    ADMINISTRADOR,
    RECEPCION,
    TECNICO,
    cliente_http,
    conflicto,
    ok,
    repo_ordenes,
)


def _luhn(base: str) -> str:
    """``base`` (14 digitos) con su digito de control: un IMEI valido."""
    total = 0
    for i, c in enumerate(reversed(base)):
        d = int(c)
        if i % 2 == 0:
            d *= 2
            d = d - 9 if d > 9 else d
        total += d
    return base + str((10 - total % 10) % 10)


IMEI_A = _luhn("35693803564380")
IMEI_B = _luhn("49015420323751")
IMEI_C = _luhn("35209900176148")

PROHIBIDOS = {
    "pin",
    "pin_desbloqueo",
    "observaciones",
    "falla_reportada",
    "notas",
    "trabajos",
    "reparaciones_detail",
    "precio",
    "precios",
    "garantia",
    "garantias",
    "pagos",
    "saldo",
    "documentos",
}


@pytest.fixture
def api(tmp_path):
    with cliente_http(tmp_path) as cliente:
        yield cliente


def _crear(
    api,
    nombre="Ana Gómez",
    dni=None,
    telefono="341-555",
    imei=None,
    cliente_id=None,
    equipo_id=None,
    modelo="iPhone 14",
):
    cliente = {"nombre_apellido": nombre, "telefono": telefono}
    if dni:
        cliente["dni"] = dni
    if cliente_id:
        cliente["id"] = cliente_id
    equipo = {
        "marca": "Apple",
        "modelo": modelo,
        "color": "Negro",
        "falla_reportada": "No carga (dato privado).",
    }
    if imei:
        equipo["imei"] = imei
    if equipo_id:
        equipo["id"] = equipo_id
    return ok(
        api.post(
            "/api/orders",
            json={
                "usuario_id": RECEPCION,
                "cliente": cliente,
                "equipo": equipo,
            },
        )
    )


def _entregar(tmp_path, orden_id):
    """Cierra la Orden en el almacenamiento (E1: ENTREGADA)."""
    repo = repo_ordenes(tmp_path)
    orden = repo.obtener(orden_id)
    orden.estado_workflow = EstadoWorkflow.ENTREGADA
    repo.guardar(orden)


def _buscar(api, q, usuario=RECEPCION):
    return api.get(
        "/api/clients/search", params={"q": q, "usuario_id": usuario}
    )


def _nombres(resultado):
    return [c["nombre"] for c in resultado["clientes"]]


# --- Reglas puras ---------------------------------------------------------


@pytest.mark.parametrize(
    ("q", "criterio", "valor"),
    [
        ("30123456", CriterioBusqueda.DNI, "30123456"),
        (" 30.123.456 ", CriterioBusqueda.DNI, "30123456"),
        ("07123456", CriterioBusqueda.DNI, "7123456"),
        ("35693803564380", CriterioBusqueda.IMEI, "35693803564380"),
        ("356938-035643-809", CriterioBusqueda.IMEI, "356938035643809"),
        ("0012345678901234", CriterioBusqueda.IMEI, "0012345678901234"),
        ("Ana", CriterioBusqueda.NOMBRE, "ana"),
        ("  PÉREZ  María ", CriterioBusqueda.NOMBRE, "perez maria"),
        ("an", CriterioBusqueda.INSUFICIENTE, "an"),
        ("a b", CriterioBusqueda.INSUFICIENTE, "a b"),
        ("", CriterioBusqueda.INSUFICIENTE, ""),
        ("12345", CriterioBusqueda.INSUFICIENTE, "12345"),
        ("1234567890", CriterioBusqueda.INSUFICIENTE, "1234567890"),
    ],
)
def test_clasifica_la_busqueda(q, criterio, valor):
    interpretado = clasificar_busqueda(q)
    assert (interpretado.criterio, interpretado.valor) == (criterio, valor)


def test_normaliza_mayusculas_y_acentos():
    assert normalizar_texto("ÁÉÍÓÚ Ü Ñandú") == "aeiou u nandu"


# --- Criterios ------------------------------------------------------------


def test_busca_por_dni(api):
    creada = _crear(api, nombre="Ana Gómez", dni="30123456", imei=IMEI_A)
    _crear(api, nombre="Otro Cliente", dni="20111222")

    resultado = ok(_buscar(api, "30.123.456"))

    assert resultado["criterio"] == "DNI"
    (cliente,) = resultado["clientes"]
    assert cliente["cliente_id"] == creada["cliente"]["id"]
    assert cliente["dni"] == "30123456"
    assert cliente["telefono"] == "341-555"
    assert cliente["ordenes"] == 1
    (equipo,) = cliente["equipos"]
    assert equipo["imei"] == IMEI_A
    assert equipo["equipo_id"] == creada["equipo"]["id"]
    assert equipo["ultima_orden_id"] == creada["id"]
    assert resultado["clientes_con_imei"] is None


def test_nombre_parcial_sin_mayusculas_ni_acentos(api):
    _crear(api, nombre="María José Pérez")
    _crear(api, nombre="Juan Gómez")

    for q in ("PEREZ", "pér", "maria", "JOSÉ"):
        assert _nombres(ok(_buscar(api, q))) == ["María José Pérez"], q


def test_nombre_y_apellido_exige_todas_las_palabras(api):
    _crear(api, nombre="Ana Gómez")
    _crear(api, nombre="Ana Rodríguez")
    _crear(api, nombre="Carlos Gomez")

    resultado = ok(_buscar(api, "gomez ana"))

    assert resultado["criterio"] == "NOMBRE"
    assert _nombres(resultado) == ["Ana Gómez"]
    assert sorted(_nombres(ok(_buscar(api, "gomez")))) == [
        "Ana Gómez",
        "Carlos Gomez",
    ]


def test_imei_de_un_cliente(api):
    creada = _crear(api, nombre="Ana Gómez", imei=IMEI_A)
    _crear(api, nombre="Otro", imei=IMEI_B)

    resultado = ok(_buscar(api, IMEI_A))

    assert resultado["criterio"] == "IMEI"
    assert resultado["clientes_con_imei"] == 1
    (cliente,) = resultado["clientes"]
    assert cliente["cliente_id"] == creada["cliente"]["id"]


def test_imei_en_varios_clientes_devuelve_todos(api, tmp_path):
    primera = _crear(api, nombre="Ana Gómez", imei=IMEI_A)
    _entregar(tmp_path, primera["id"])
    segunda = _crear(api, nombre="Bruno Díaz", imei=IMEI_A)

    resultado = ok(_buscar(api, IMEI_A))

    assert resultado["clientes_con_imei"] == 2
    # El de Orden mas reciente primero.
    assert [c["cliente_id"] for c in resultado["clientes"]] == [
        segunda["cliente"]["id"],
        primera["cliente"]["id"],
    ]


def test_identificador_provisional(api, tmp_path):
    creada = _crear(api, nombre="Ana Gómez")
    repo = repo_ordenes(tmp_path)
    orden = repo.obtener(creada["id"])
    orden.equipo.identificador_provisional = "001234567890123"
    repo.guardar(orden)

    resultado = ok(_buscar(api, "001234567890123"))

    (cliente,) = resultado["clientes"]
    (equipo,) = cliente["equipos"]
    assert equipo["identificador_provisional"] == "001234567890123"
    assert equipo["imei"] is None


# --- Equipos y Orden abierta ----------------------------------------------


def test_equipos_sin_duplicar_y_orden_abierta(api, tmp_path):
    """Dos Ordenes del mismo Equipo (la primera entregada) y otro Equipo:
    dos Equipos distintos, con los datos de su Orden mas reciente."""
    primera = _crear(api, nombre="Ana Gómez", imei=IMEI_A)
    cliente_id = primera["cliente"]["id"]
    equipo_id = primera["equipo"]["id"]
    _entregar(tmp_path, primera["id"])
    segunda = _crear(
        api,
        nombre="Ana Gómez",
        imei=IMEI_A,
        cliente_id=cliente_id,
        equipo_id=equipo_id,
    )
    otra = _crear(
        api,
        nombre="Ana Gómez",
        imei=IMEI_B,
        cliente_id=cliente_id,
        modelo="iPhone 15",
    )
    _entregar(tmp_path, otra["id"])

    (cliente,) = ok(_buscar(api, "ana gomez"))["clientes"]

    assert cliente["ordenes"] == 3
    por_imei = {e["imei"]: e for e in cliente["equipos"]}
    assert len(cliente["equipos"]) == 2 == len(por_imei)
    repetido = por_imei[IMEI_A]
    assert repetido["equipo_id"] == equipo_id
    assert repetido["ultima_orden_id"] == segunda["id"]
    # La segunda sigue abierta; la del otro Equipo esta entregada.
    assert repetido["orden_abierta_id"] == segunda["id"]
    assert por_imei[IMEI_B]["orden_abierta_id"] is None
    assert por_imei[IMEI_B]["modelo"] == "iPhone 15"


def test_orden_entregada_no_es_abierta(api, tmp_path):
    creada = _crear(api, nombre="Ana Gómez", imei=IMEI_A)
    (equipo,) = ok(_buscar(api, IMEI_A))["clientes"][0]["equipos"]
    assert equipo["orden_abierta_id"] == creada["id"]

    _entregar(tmp_path, creada["id"])

    (equipo,) = ok(_buscar(api, IMEI_A))["clientes"][0]["equipos"]
    assert equipo["orden_abierta_id"] is None
    assert equipo["ultima_orden_id"] == creada["id"]


# --- Contrato -------------------------------------------------------------


def _claves(valor):
    if isinstance(valor, dict):
        for clave, interno in valor.items():
            yield clave
            yield from _claves(interno)
    elif isinstance(valor, list):
        for interno in valor:
            yield from _claves(interno)


def test_no_expone_datos_privados(api):
    _crear(api, nombre="Ana Gómez", dni="30123456", imei=IMEI_A)

    respuesta = _buscar(api, "30123456")
    resultado = ok(respuesta)

    assert not set(_claves(resultado)) & PROHIBIDOS
    assert "dato privado" not in respuesta.text
    (cliente,) = resultado["clientes"]
    assert set(cliente) == {
        "cliente_id",
        "nombre",
        "dni",
        "telefono",
        "email",
        "ordenes",
        "ultima_orden_en",
        "equipos",
    }
    assert set(cliente["equipos"][0]) == {
        "equipo_id",
        "imei",
        "identificador_provisional",
        "numero_serie",
        "marca",
        "modelo",
        "variante",
        "color",
        "ultima_orden_id",
        "ultima_orden_en",
        "orden_abierta_id",
        "orden_abierta_otro_cliente",
        "hay_orden_abierta",
    }


def test_datos_actuales_del_cliente(api):
    """Con dos Ordenes, los datos son los de la mas reciente."""
    primera = _crear(api, nombre="ana gomes", telefono="111")
    _crear(
        api,
        nombre="Ana Gómez",
        telefono="222",
        cliente_id=primera["cliente"]["id"],
    )

    (cliente,) = ok(_buscar(api, "gomez"))["clientes"]

    assert (cliente["nombre"], cliente["telefono"]) == ("Ana Gómez", "222")


def test_tecnico_no_puede_buscar(api):
    _crear(api, nombre="Ana Gómez")

    conflicto(_buscar(api, "gomez", usuario=TECNICO))


def test_administracion_puede_buscar(api):
    _crear(api, nombre="Ana Gómez")

    assert _nombres(ok(_buscar(api, "gomez", usuario=ADMINISTRADOR))) == [
        "Ana Gómez"
    ]


@pytest.mark.parametrize("q", ["", "an", "  a  ", "12345"])
def test_busqueda_corta_devuelve_lista_vacia_con_mensaje(api, q):
    _crear(api, nombre="Ana Gómez")

    resultado = ok(_buscar(api, q))

    assert resultado["criterio"] == "INSUFICIENTE"
    assert resultado["clientes"] == []
    assert "al menos 3 letras" in resultado["mensaje"]


def test_sin_resultados(api):
    _crear(api, nombre="Ana Gómez")

    resultado = ok(_buscar(api, "zzzz"))

    assert resultado["clientes"] == []
    assert resultado["truncado"] is False


def test_tope_de_20_el_mas_reciente_primero(api):
    for i in range(22):
        _crear(api, nombre=f"Cliente Tope {i:02d}")

    resultado = ok(_buscar(api, "tope"))

    assert resultado["limite"] == 20
    assert resultado["truncado"] is True
    assert len(resultado["clientes"]) == 20
    assert _nombres(resultado)[0] == "Cliente Tope 21"
    assert "Cliente Tope 00" not in _nombres(resultado)


def test_la_busqueda_no_guarda_nada(api, tmp_path):
    _crear(api, nombre="Ana Gómez")
    antes = {
        p.name: p.read_bytes() for p in (tmp_path / "ordenes").glob("*.json")
    }

    ok(_buscar(api, "gomez"))

    despues = {
        p.name: p.read_bytes() for p in (tmp_path / "ordenes").glob("*.json")
    }
    assert despues == antes


def test_busqueda_demasiado_larga_se_rechaza(api):
    respuesta = api.get(
        "/api/clients/search",
        params={"q": "a" * 101, "usuario_id": RECEPCION},
    )
    assert respuesta.status_code == 422


def test_tope_de_palabras():
    criterio = clasificar_busqueda("uno dos tres cuatro cinco seis siete")
    assert criterio.criterio == CriterioBusqueda.NOMBRE
    assert len(criterio.palabras) == 6


# --- D-2 ampliado (13/12/2026): Orden abierta del mismo Equipo, de cualquier
# cliente, reconocido por IMEI o numero de serie ---------------------------


def _equipo_de(resultado, nombre):
    cliente = next(c for c in resultado["clientes"] if c["nombre"] == nombre)
    return cliente["equipos"][0]


def test_orden_abierta_de_otro_cliente_por_imei(api, tmp_path):
    abierta_a = _crear(api, nombre="Ana Gómez", dni="30123456", imei=IMEI_A)
    cerrada_b = _crear(api, nombre="Bruno Díaz", dni="31222333", imei=IMEI_A)
    _entregar(tmp_path, cerrada_b["id"])

    equipo = _equipo_de(ok(_buscar(api, "31222333")), "Bruno Díaz")

    assert equipo["hay_orden_abierta"] is True
    assert equipo["orden_abierta_otro_cliente"] is True
    assert equipo["orden_abierta_id"] == abierta_a["id"]
    # Nunca se informan datos del otro cliente.
    assert "Ana" not in _buscar(api, "31222333").text


def test_la_orden_abierta_propia_no_es_de_otro_cliente(api):
    propia = _crear(api, nombre="Ana Gómez", dni="30123456", imei=IMEI_A)

    equipo = _equipo_de(ok(_buscar(api, "30123456")), "Ana Gómez")

    assert equipo["orden_abierta_id"] == propia["id"]
    assert equipo["orden_abierta_otro_cliente"] is False
    assert equipo["hay_orden_abierta"] is True


def test_sin_orden_abierta_del_mismo_equipo(api, tmp_path):
    otra = _crear(api, nombre="Ana Gómez", dni="30123456", imei=IMEI_A)
    _crear(api, nombre="Bruno Díaz", dni="31222333", imei=IMEI_B)
    _entregar(tmp_path, otra["id"])

    equipo = _equipo_de(ok(_buscar(api, "30123456")), "Ana Gómez")

    assert equipo["hay_orden_abierta"] is False
    assert equipo["orden_abierta_id"] is None


def test_sin_consultar_ordenes_se_avisa_sin_el_codigo(api, tmp_path):
    _crear(api, nombre="Ana Gómez", dni="30123456", imei=IMEI_A)
    cerrada_b = _crear(api, nombre="Bruno Díaz", dni="31222333", imei=IMEI_A)
    _entregar(tmp_path, cerrada_b["id"])
    politica = {"ORDENES_CONSULTAR": (RolUsuario.ADMINISTRADOR,)}

    with permisos.politica_vigente(lambda: politica):
        equipo = _equipo_de(ok(_buscar(api, "31222333")), "Bruno Díaz")

    assert equipo["hay_orden_abierta"] is True
    assert equipo["orden_abierta_otro_cliente"] is True
    assert equipo["orden_abierta_id"] is None


def test_misma_identidad_por_serie_sin_imei():
    from app.domain.busqueda_clientes import misma_identidad

    a = SimpleNamespace(
        equipo=SimpleNamespace(id="EQ-1", imei=None, numero_serie="sn 01")
    )
    b = SimpleNamespace(
        equipo=SimpleNamespace(id="EQ-2", imei=None, numero_serie="SN01")
    )
    c = SimpleNamespace(
        equipo=SimpleNamespace(id="EQ-3", imei=None, numero_serie=None)
    )
    assert misma_identidad(a, b)
    assert not misma_identidad(a, c)
    assert not misma_identidad(c, SimpleNamespace(equipo=SimpleNamespace(
        id="EQ-4", imei=None, numero_serie=None)))
