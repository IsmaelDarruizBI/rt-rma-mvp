"""B1 de E5-A, de punta a punta: la herramienta de validacion contra la
aplicacion real (FastAPI y PostgreSQL), con autenticacion de Supabase
(tokens firmados con una clave de prueba), las cuatro cuentas de rol
vinculadas y el almacenamiento en memoria. Sin red: el transporte de la
herramienta va al ``TestClient`` y a un Supabase Auth simulado.

Confirma lo que E5-A espera del UAT (runbook, seccion 24):

- la matriz de permisos de la API coincide con la que informa ``/api/me``;
- la prueba de almacenamiento (``recuento_completo=false``) guarda el PDF
  sintetico, se rechaza con ``CONFIRMACION_REQUERIDA`` y no crea
  conciliaciones, ajustes, movimientos ni acciones, ni cambia saldos;
- el objeto se identifica sin ambiguedad para su limpieza, y la limpieza
  nunca borra un documento ajeno;
- cada lectura del PDF queda registrada con la correlacion del pedido (B2).
"""

import importlib.util
import json
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import pytest

pytest.importorskip("psycopg_pool")
pytest.importorskip("pdfplumber")

import jwt  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402

from app.api.seguridad import Autenticacion  # noqa: E402
from app.application import conciliacion_inventario as aplicacion  # noqa: E402
from app.core.autenticacion import (  # noqa: E402
    VerificadorDeTokens,
    parametros_de,
)
from app.core.config import Settings  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres.test_conciliacion_aplicar_postgres import (  # noqa: E402
    entorno,
)
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
    admin,
    api,
    armar,
    base,
    corpus,
    plantilla,
)

__all__ = ["admin", "api", "armar", "base", "corpus", "entorno", "plantilla"]

pytestmark = pytest.mark.postgres

RUTA = (
    Path(__file__).resolve().parents[4]
    / "supabase"
    / "scripts"
    / "validacion_uat"
    / "validar_conciliacion.py"
)
_spec = importlib.util.spec_from_file_location("validar_conciliacion", RUTA)
val = importlib.util.module_from_spec(_spec)
sys.modules["validar_conciliacion"] = val
_spec.loader.exec_module(val)

DESTINO = val.cargar_destinos()["uat"]
HOST = DESTINO.backend_hosts[0]
EMISOR = f"{DESTINO.supabase_url}/auth/v1"
CLAVE = ec.generate_private_key(ec.SECP256R1())
CUENTAS = {
    "administracion": f.ADMINISTRADOR,
    "coordinacion": f.COORDINADOR,
    "recepcion": f.RECEPCION,
    "tecnico": f.TECNICO,
}
IDENTIDAD = {codigo: str(uuid.uuid4()) for codigo in CUENTAS.values()}
CONTRASENA = "contrasena-ficticia"
PUBLICABLE = "sb_publishable_ficticia"

CONTROL = (
    "select (select count(*) from rma.conciliacion_inventario),"
    " (select count(*) from rma.conciliacion_inventario_linea),"
    " (select count(*) from rma.conciliacion_inventario_movimiento),"
    " (select count(*) from rma.movimiento_inventario),"
    " (select coalesce(sum(stock_fisico), 0) from rma.insumo),"
    " (select coalesce(sum(stock_reservado), 0) from rma.insumo),"
    " (select count(*) from rma.accion_usuario),"
    " (select count(*) from rma.inventario_exclusion),"
    " (select count(*) from rma.cambio_configuracion)"
)


@pytest.fixture(autouse=True)
def _lectura_en_proceso(monkeypatch):
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "0")


def _token(identidad: str) -> str:
    ahora = int(time.time())
    return jwt.encode(
        {
            "sub": identidad,
            "iss": EMISOR,
            "aud": "authenticated",
            "role": "authenticated",
            "iat": ahora,
            "exp": ahora + 3600,
        },
        CLAVE,
        algorithm="ES256",
        headers={"kid": "prueba"},
    )


@pytest.fixture
def uat(entorno, base, tmp_path, monkeypatch):
    """La aplicacion como en el UAT: autenticacion real de Supabase (con la
    clave publica de prueba) y las cuentas de rol vinculadas."""
    app, cliente, almacen = entorno
    for codigo, identidad in IDENTIDAD.items():
        _ejecutar(
            base,
            f"update rma.usuario set auth_user_id = '{identidad}' "
            f"where codigo = '{codigo}'",
        )
    settings = Settings(
        data_dir=tmp_path,
        auth_modo="supabase",
        auth_supabase_url=DESTINO.supabase_url,
    )
    app.state.autenticacion = Autenticacion(
        VerificadorDeTokens(
            parametros_de(settings), lambda _: CLAVE.public_key()
        )
    )
    lecturas: list[dict] = []
    monkeypatch.setattr(
        aplicacion.mediciones,
        "registrar",
        lambda evento, datos: lecturas.append(dict(datos)),
    )

    def transporte(metodo, url, encabezados, cuerpo):
        partes = urlsplit(url)
        if partes.path == "/auth/v1/token":
            datos = json.loads(cuerpo)
            assert datos["password"] == CONTRASENA
            codigo = CUENTAS[datos["email"].split("@")[0]]
            return val.Respuesta(
                200,
                json.dumps(
                    {"access_token": _token(IDENTIDAD[codigo])}
                ).encode(),
            )
        assert partes.hostname == f"conc---{HOST}"
        ruta = partes.path + (f"?{partes.query}" if partes.query else "")
        r = cliente.request(
            metodo, ruta, headers=dict(encabezados), content=cuerpo
        )
        return val.Respuesta(r.status_code, r.content, dict(r.headers))

    return app, almacen, transporte, lecturas


def _destinos(tmp_path) -> Path:
    """El registro real, salvo la documentacion: la aplicacion de prueba se
    crea en modo demo y la publica (en el UAT, 404; lo exige el registro)."""
    datos = json.loads(val.DESTINOS.read_text(encoding="utf-8"))
    datos["destinos"][0]["documentacion_publica"] = True
    ruta = tmp_path / "destinos.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


def _correr(tmp_path, transporte, nombre, *extra):
    consola: list[str] = []
    salida = tmp_path / f"{nombre}.json"
    codigo = val.main(
        [
            "--destinos", str(_destinos(tmp_path)),
            "--destino", "uat",
            "--backend", f"https://conc---{HOST}",
            "--salida", str(salida),
            "--repeticiones", "2",
            *extra,
        ],
        transporte=transporte,
        pedir_contrasena=lambda _: CONTRASENA,
        entorno={"SUPABASE_PUBLISHABLE_KEY": PUBLICABLE},
        salida_consola=consola.append,
    )
    return codigo, consola, json.loads(salida.read_text(encoding="utf-8"))


def _fallidas(resultado):
    return [o for o in resultado["operaciones"] if not o["ok"]]


def test_solo_lectura_la_api_coincide_con_los_permisos(uat, base, tmp_path):
    _, almacen, transporte, lecturas = uat
    antes = _sql(base, CONTROL)
    codigo, consola, resultado = _correr(tmp_path, transporte, "lectura")
    assert codigo == 0, (consola, _fallidas(resultado))
    assert _sql(base, CONTROL) == antes
    assert almacen.objetos == {}
    sesiones = {
        o["cuenta"]: o["detalle"]
        for o in resultado["operaciones"]
        if o["nombre"] == "sesion_me"
    }
    assert {c for c, d in sesiones.items() if d["concilia"]} == {
        "administracion", "coordinacion",
    }
    assert all(d["como_el_predeterminado"] for d in sesiones.values())
    denegados = {
        (o["cuenta"], o["estado"])
        for o in resultado["operaciones"]
        if o["nombre"].startswith("permiso_")
        and o["cuenta"] in ("recepcion", "tecnico")
    }
    assert denegados == {("recepcion", 403), ("tecnico", 403)}
    # B2: cada lectura del PDF con la correlacion del pedido.
    assert lecturas
    assert all(
        d["correlacion"].startswith(f"val-{resultado['corrida']}-")
        for d in lecturas
    )


def test_almacenamiento_guarda_el_pdf_sin_tocar_la_base(uat, base, tmp_path):
    _, almacen, transporte, _ = uat
    antes = _sql(base, CONTROL)
    codigo, consola, resultado = _correr(
        tmp_path, transporte, "almacenamiento",
        "--cuentas", "administracion",
        "--escritura", "almacenamiento",
        "--confirmar", "uat/almacenamiento",
    )
    assert codigo == 0, (consola, _fallidas(resultado))
    # Sin conciliaciones, lineas, vinculos, movimientos, saldos, acciones,
    # exclusiones ni auditoria nuevos.
    assert _sql(base, CONTROL) == antes
    (recurso,) = resultado["recursos_sinteticos"]
    assert list(almacen.objetos) == [recurso["clave"]]
    contenido, tipo = almacen.objetos[recurso["clave"]]
    assert tipo == "application/pdf"
    assert val.clave_documento(contenido) == recurso["clave"]
    assert recurso["corrida"] == resultado["corrida"]
    rechazo = next(
        o for o in resultado["operaciones"]
        if o["nombre"] == "almacenamiento_sin_confirmar"
    )
    assert (rechazo["estado"], rechazo["codigo"]) == (
        409, "CONFIRMACION_REQUERIDA",
    )


def test_la_limpieza_borra_solo_el_sintetico(uat, base, tmp_path):
    _, almacen, transporte, _ = uat
    codigo, _, previo = _correr(
        tmp_path, transporte, "almacenamiento",
        "--cuentas", "administracion",
        "--escritura", "almacenamiento",
        "--confirmar", "uat/almacenamiento",
    )
    assert codigo == 0
    (recurso,) = previo["recursos_sinteticos"]
    recursos = tmp_path / "almacenamiento.json"
    limpiar = (
        "--cuentas", "administracion",
        "--escritura", "limpieza",
        "--confirmar", "uat/limpieza",
        "--recursos", str(recursos),
    )

    # Menos de 24 h: espera, no borra.
    codigo, _, _ = _correr(tmp_path, transporte, "limpieza1", *limpiar)
    assert codigo == 1
    assert recurso["clave"] in almacen.objetos

    # Un huerfano ajeno y viejo: no aplica (la limpieza de la API lo
    # borraria tambien).
    viejo = datetime.now(UTC) - timedelta(hours=25)
    almacen.fechas[recurso["clave"]] = viejo
    ajeno = "conciliaciones/" + "c" * 64 + ".pdf"
    almacen.guardar(ajeno, b"%PDF ajeno", "application/pdf")
    almacen.fechas[ajeno] = viejo
    codigo, _, _ = _correr(tmp_path, transporte, "limpieza2", *limpiar)
    assert codigo == 1
    assert set(almacen.objetos) == {recurso["clave"], ajeno}

    # Solo el propio: lo borra, queda auditado y se verifica.
    almacen.eliminar(ajeno)
    acciones = _sql(base, "select count(*) from rma.accion_usuario")[0][0]
    codigo, consola, resultado = _correr(
        tmp_path, transporte, "limpieza3", *limpiar
    )
    assert codigo == 0, (consola, _fallidas(resultado))
    assert almacen.objetos == {}
    assert _sql(base, "select count(*) from rma.accion_usuario")[0][0] == (
        acciones + 1
    )
    codigo, _, _ = _correr(
        tmp_path, transporte, "verificacion",
        "--cuentas", "administracion",
        "--verificar-limpieza", str(recursos),
    )
    assert codigo == 0
