"""B1 de E5-A: la herramienta de validacion de la conciliacion por la API
(``supabase/scripts/validacion_uat/validar_conciliacion.py``), sin red:
destino y URL, confirmaciones, produccion, credenciales fuera de la salida,
lectura por defecto y una limpieza que nunca toca documentos ajenos. La
prueba de punta a punta, con la aplicacion real y PostgreSQL, esta en
``tests/postgres/test_validar_conciliacion_postgres.py``.
"""

import importlib.util
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

pytest.importorskip("pdfplumber")

RUTA = (
    Path(__file__).resolve().parents[3]
    / "supabase"
    / "scripts"
    / "validacion_uat"
    / "validar_conciliacion.py"
)
_spec = importlib.util.spec_from_file_location("validar_conciliacion", RUTA)
val = importlib.util.module_from_spec(_spec)
sys.modules["validar_conciliacion"] = val
_spec.loader.exec_module(val)

HOST = "rt-rma-uat-api-20178227259.southamerica-east1.run.app"
CONTRASENA = "contrasena-de-prueba-NO-DEBE-APARECER"
PUBLICABLE = "sb_publishable_" + "ficticia"  # corta: no parece una clave real
TOKEN = "token-ficticio-de-prueba-NO-DEBE-APARECER"


@pytest.fixture
def destino():
    return val.cargar_destinos()["uat"]


# --- Destino y URL -----------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [f"https://{HOST}", f"https://{HOST}/", f"https://conc---{HOST}"],
)
def test_acepta_el_backend_del_destino_y_sus_etiquetas(destino, url):
    assert val.validar_backend(destino, url).startswith("https://")


@pytest.mark.parametrize(
    "url",
    [
        f"http://{HOST}",
        f"https://usuario@{HOST}",
        f"https://{HOST}:8443",
        f"https://{HOST}/api",
        f"https://{HOST}?x=1",
        "https://otro-servicio.run.app",
        f"https://{HOST}.evil.example",
        f"https://evil.example---{HOST}",
        f"https://etiqueta---otro-{HOST}",
        "https://conc---otro.run.app",
    ],
)
def test_rechaza_cualquier_otro_backend(destino, url):
    with pytest.raises(val.Rechazo):
        val.validar_backend(destino, url)


def test_produccion_no_esta_entre_los_destinos():
    destinos = val.cargar_destinos()
    assert not any(d.produccion for d in destinos.values())


def test_la_salida_nunca_va_dentro_del_repositorio(tmp_path):
    with pytest.raises(val.Rechazo):
        val.validar_salida(val.REPOSITORIO / "resultado.json")
    with pytest.raises(val.Rechazo):
        val.validar_salida(val.BACKEND / "tests" / "resultado.json")
    assert val.validar_salida(tmp_path / "r.json") == (tmp_path / "r.json")


# --- Escrituras --------------------------------------------------------------


def test_una_escritura_exige_su_confirmacion_exacta(destino):
    with pytest.raises(val.Rechazo, match="--confirmar uat/almacenamiento"):
        val.validar_escrituras(destino, ["almacenamiento"], [], None, {})
    with pytest.raises(val.Rechazo):
        val.validar_escrituras(
            destino, ["almacenamiento"], ["uat/limpieza"], None, {}
        )
    assert val.validar_escrituras(
        destino, ["almacenamiento"], ["uat/almacenamiento"], None, {}
    ) == ("almacenamiento",)


def test_una_escritura_que_el_destino_no_permite_se_rechaza(tmp_path):
    datos = json.loads(val.DESTINOS.read_text(encoding="utf-8"))
    datos["destinos"][0]["escrituras_permitidas"] = []
    ruta = tmp_path / "destinos.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    destino = val.cargar_destinos(ruta)["uat"]
    with pytest.raises(val.Rechazo, match="no permite"):
        val.validar_escrituras(
            destino, ["almacenamiento"], ["uat/almacenamiento"], None, {}
        )


def _produccion(tmp_path):
    datos = json.loads(val.DESTINOS.read_text(encoding="utf-8"))
    prod = dict(datos["destinos"][0], nombre="prod", produccion=True)
    datos["destinos"].append(prod)
    ruta = tmp_path / "destinos.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return val.cargar_destinos(ruta)["prod"]


def test_produccion_exige_una_autorizacion_especifica(tmp_path):
    prod = _produccion(tmp_path)
    confirmada = ["prod/almacenamiento"]
    with pytest.raises(val.Rechazo, match="Producción"):
        val.validar_escrituras(prod, ["almacenamiento"], confirmada, None, {})
    with pytest.raises(val.Rechazo, match="Producción"):
        val.validar_escrituras(
            prod,
            ["almacenamiento"],
            confirmada,
            "AUT-1",
            {"RMA_VALIDACION_AUTORIZACION": "AUT-2"},
        )
    assert val.validar_escrituras(
        prod,
        ["almacenamiento"],
        confirmada,
        "AUT-1",
        {"RMA_VALIDACION_AUTORIZACION": "AUT-1"},
    )
    # Solo lectura: no hace falta autorizacion.
    assert val.validar_escrituras(prod, [], [], None, {}) == ()


# --- Una corrida completa con un backend simulado ----------------------------


class Simulado:
    """Supabase Auth y el backend, en memoria. Administracion y Coordinacion
    concilian; Recepcion y Tecnico no."""

    PERMISOS = {
        "administracion": [
            "INVENTARIO_CONCILIAR",
            "CONFIGURACION_ADMINISTRAR",
        ],
        "coordinacion": ["INVENTARIO_CONCILIAR"],
        "recepcion": [],
        "tecnico": [],
    }
    ROLES = {
        "administracion": "ADMINISTRADOR",
        "coordinacion": "COORDINADOR_RMA",
        "recepcion": "RECEPCION",
        "tecnico": "TECNICO",
    }

    def __init__(self, huerfanos=(), recientes=()):
        self.pedidos = []
        self.huerfanos = list(huerfanos)
        self.recientes = list(recientes)
        self.guardados = []

    def __call__(self, metodo, url, encabezados, cuerpo):
        partes = urlsplit(url)
        consulta = {k: v[0] for k, v in parse_qs(partes.query).items()}
        self.pedidos.append((metodo, partes.path, consulta, dict(encabezados)))
        if partes.path == "/auth/v1/token":
            datos = json.loads(cuerpo)
            assert datos["password"] == CONTRASENA
            assert encabezados["apikey"] == PUBLICABLE
            cuenta = datos["email"].split("@")[0]
            return val.Respuesta(
                200, json.dumps({"access_token": f"{TOKEN}.{cuenta}"}).encode()
            )
        if partes.path == "/health":
            return val.Respuesta(200, b'{"status":"ok"}')
        if partes.path == "/docs":
            return val.Respuesta(404, b"")
        autorizacion = encabezados.get("Authorization", "")
        if not autorizacion.startswith(f"Bearer {TOKEN}."):
            return val.Respuesta(401, b"")
        cuenta = autorizacion.rsplit(".", 1)[1]
        permisos = self.PERMISOS[cuenta]
        if partes.path == "/api/me":
            return self._json(
                {
                    "id": cuenta.upper(),
                    "roles": [self.ROLES[cuenta]],
                    "permisos": permisos,
                }
            )
        assert consulta["usuario_id"] == cuenta.upper()
        concilia = "INVENTARIO_CONCILIAR" in permisos
        if partes.path == "/api/admin/config-changes":
            return self._json([]) if permisos else self._error(403, "X")
        if not concilia:
            return self._error(403, "PERMISO_DENEGADO")
        if partes.path.endswith("/document"):
            return self._error(404, "NO_ENCONTRADO")
        if partes.path.endswith("/preview"):
            return self._json(
                {"lineas": [{"sku": "SECRETO-1", "nombre": "Nombre secreto"}],
                 "excepciones": [{"codigo": "SKU_DESCONOCIDO",
                                  "sku": "SECRETO-1"}]}
            )
        if partes.path.endswith("/orphan-documents"):
            if consulta.get("aplicar") == "true":
                eliminados, self.huerfanos = self.huerfanos, []
                return self._json({"eliminados": eliminados})
            return self._json(
                {"huerfanos": self.huerfanos,
                 "recientes_conservados": self.recientes + self.guardados}
            )
        if partes.path == "/api/inventory/reconciliations":
            if metodo == "GET":
                return self._json([])
            assert consulta["recuento_completo"] == "false"
            self.guardados.append(val.clave_documento(cuerpo))
            return self._error(409, "CONFIRMACION_REQUERIDA")
        if partes.path == "/api/inventory/exclusions":
            return self._json([])
        raise AssertionError(partes.path)

    @staticmethod
    def _json(datos):
        return val.Respuesta(200, json.dumps(datos).encode())

    @staticmethod
    def _error(estado, codigo):
        return val.Respuesta(
            estado,
            json.dumps(
                {"error": {"codigo": codigo,
                           "mensaje": "fila SECRETO-1 ilegible"}}
            ).encode(),
        )


def _correr(tmp_path, simulado, *extra, entorno=None):
    consola: list[str] = []
    salida = tmp_path / "resultado.json"
    codigo = val.main(
        [
            "--destino", "uat",
            "--backend", f"https://conc---{HOST}",
            "--salida", str(salida),
            "--repeticiones", "1",
            *extra,
        ],
        transporte=simulado,
        pedir_contrasena=lambda _: CONTRASENA,
        entorno=entorno or {"SUPABASE_PUBLISHABLE_KEY": PUBLICABLE},
        salida_consola=consola.append,
    )
    texto = salida.read_text(encoding="utf-8") if salida.exists() else ""
    return codigo, consola, texto


def test_por_defecto_solo_lee_y_la_matriz_de_permisos_coincide(tmp_path):
    simulado = Simulado()
    codigo, consola, texto = _correr(tmp_path, simulado)
    assert codigo == 0, consola
    resultado = json.loads(texto)
    assert resultado["escrituras"] == []
    assert resultado["recursos_sinteticos"] == []
    assert {o["tipo"] for o in resultado["operaciones"]} <= {
        "lectura", "comprobacion",
    }
    # Nunca se intento aplicar ni limpiar.
    for metodo, ruta, consulta, _ in simulado.pedidos:
        assert not (metodo == "POST"
                    and ruta == "/api/inventory/reconciliations")
        assert consulta.get("aplicar") != "true"
    # Los permisos de cada cuenta, como los predeterminados.
    assert all(
        o["detalle"]["como_el_predeterminado"]
        for o in resultado["operaciones"] if o["nombre"] == "sesion_me"
    )
    # 4 cuentas por 6 operaciones de permisos, todas como se esperaba.
    permisos = [o for o in resultado["operaciones"]
                if o["nombre"].startswith("permiso_")]
    assert len(permisos) == 24 and all(o["ok"] for o in permisos)
    # Cada pedido lleva su correlacion.
    assert all(
        e.get("X-Request-ID", "").startswith(f"val-{resultado['corrida']}-")
        for _, ruta, _, e in simulado.pedidos if ruta != "/auth/v1/token"
    )


def test_ninguna_credencial_ni_contenido_llega_a_la_salida(tmp_path):
    codigo, consola, texto = _correr(
        tmp_path, Simulado(), "--escritura", "almacenamiento",
        "--confirmar", "uat/almacenamiento",
    )
    assert codigo == 0, consola
    todo = texto + "\n".join(consola)
    for secreto in (CONTRASENA, PUBLICABLE, TOKEN, "SECRETO-1",
                    "Nombre secreto", "ilegible"):
        assert secreto not in todo
    resultado = json.loads(texto)
    vista = next(o for o in resultado["operaciones"]
                 if o["nombre"] == "vista_previa_sintetico")
    assert vista["detalle"] == {
        "lineas_cantidad": 1,
        "excepciones_cantidad": 1,
        "excepciones_por_codigo": {"SKU_DESCONOCIDO": 1},
    }


def test_el_almacenamiento_identifica_su_objeto_sintetico(tmp_path):
    simulado = Simulado()
    codigo, consola, texto = _correr(
        tmp_path, simulado, "--escritura", "almacenamiento",
        "--confirmar", "uat/almacenamiento",
    )
    assert codigo == 0, consola
    resultado = json.loads(texto)
    (recurso,) = resultado["recursos_sinteticos"]
    assert recurso["clave"] == simulado.guardados[0]
    assert recurso["clave"] == f"conciliaciones/{recurso['sha256']}.pdf"
    assert recurso["corrida"] == resultado["corrida"]
    escrituras = [o for o in resultado["operaciones"]
                  if o["tipo"] == "escritura"]
    assert [o["nombre"] for o in escrituras] == [
        "almacenamiento_sin_confirmar"
    ]
    assert escrituras[0]["codigo"] == "CONFIRMACION_REQUERIDA"


def test_sin_confirmacion_no_se_conecta(tmp_path):
    simulado = Simulado()
    codigo, consola, _ = _correr(
        tmp_path, simulado, "--escritura", "almacenamiento"
    )
    assert codigo == 2
    assert simulado.pedidos == []
    assert "RECHAZADO" in consola[0]


def test_la_clave_secreta_se_rechaza(tmp_path):
    simulado = Simulado()
    codigo, consola, _ = _correr(
        tmp_path, simulado,
        entorno={"SUPABASE_PUBLISHABLE_KEY": "sb_secret_abc"},
    )
    assert codigo == 2 and simulado.pedidos == []
    assert "sb_secret_abc" not in "\n".join(consola)


def _resultado_previo(tmp_path, claves):
    ruta = tmp_path / "previo.json"
    ruta.write_text(
        json.dumps(
            {
                "herramienta": "validar_conciliacion",
                "recursos_sinteticos": [
                    {"tipo": "objeto", "clave": c} for c in claves
                ],
            }
        ),
        encoding="utf-8",
    )
    return ruta


PROPIA = "conciliaciones/" + "a" * 64 + ".pdf"
AJENA = "conciliaciones/" + "b" * 64 + ".pdf"


def _aplico(simulado) -> bool:
    return any(c.get("aplicar") == "true" for _, _, c, _ in simulado.pedidos)


def _limpiar(tmp_path, simulado):
    previo = _resultado_previo(tmp_path, [PROPIA])
    return _correr(
        tmp_path, simulado, "--cuentas", "administracion",
        "--escritura", "limpieza", "--confirmar", "uat/limpieza",
        "--recursos", str(previo),
    )


def test_la_limpieza_nunca_borra_un_documento_ajeno(tmp_path):
    simulado = Simulado(huerfanos=[PROPIA, AJENA])
    codigo, _, texto = _limpiar(tmp_path, simulado)
    assert codigo == 1
    assert simulado.huerfanos == [PROPIA, AJENA]
    assert not _aplico(simulado)
    fallida = next(o for o in json.loads(texto)["operaciones"]
                   if o["nombre"] == "limpieza")
    assert "ajenos" in fallida["detalle"]["motivo"]


def test_la_limpieza_espera_las_24_horas(tmp_path):
    simulado = Simulado(recientes=[PROPIA])
    codigo, _, _ = _limpiar(tmp_path, simulado)
    assert codigo == 1
    assert not _aplico(simulado)


def test_la_limpieza_borra_solo_lo_propio_y_lo_verifica(tmp_path):
    simulado = Simulado(huerfanos=[PROPIA])
    codigo, consola, texto = _limpiar(tmp_path, simulado)
    assert codigo == 0, consola
    nombres = [o["nombre"] for o in json.loads(texto)["operaciones"]]
    assert "limpieza_aplicada" in nombres
    assert "limpieza_sin_sinteticos" in nombres
    assert simulado.huerfanos == []


def test_un_archivo_de_recursos_ajeno_se_rechaza(tmp_path):
    ruta = tmp_path / "otro.json"
    ruta.write_text('{"herramienta": "otra"}', encoding="utf-8")
    codigo, _, _ = _correr(
        tmp_path, Simulado(), "--escritura", "limpieza",
        "--confirmar", "uat/limpieza", "--recursos", str(ruta),
    )
    assert codigo == 2


def test_las_redirecciones_no_se_siguen():
    assert val._SinRedirecciones().redirect_request(None, None, 302, "", {},
                                                    "https://x") is None
