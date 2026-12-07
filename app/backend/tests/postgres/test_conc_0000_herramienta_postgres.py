"""E5-B.1: la herramienta de CONC-0000, local y remota (simulada), sobre
PostgreSQL. Datos ficticios y PDF sinteticos; Cloud Storage simulado (nunca
se conecta a la nube).

Cubre:

- la carga inicial sin movimientos posteriores, y con consumos, reservas,
  ajustes e ingresos posteriores: CONC-0000 reconstruye el stock AL CORTE
  (no el actual), no crea movimientos ni cambia saldos;
- productos creados despues del corte, y los pendientes incorporados
  despues con su ingreso INV-INICIAL (el camino correcto) o con un ingreso
  comun (bloquea);
- SKU desconocidos, exclusiones conocidas y fechas efectivas incorrectas;
- los controles remotos: entorno, URL, servidor, confirmacion, SHA-256,
  operador, respaldo (existencia, integridad, antiguedad, inventario sin
  cambios) y versionado del bucket, sin escribir nada si alguno falla;
- reintentos, CONC-0000 ya registrada, falla dentro de la transaccion y la
  vista previa sin efectos.
"""

import hashlib
import json
import urllib.error
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qsl, unquote, urlsplit

import pytest

pytest.importorskip("psycopg_pool")
pytest.importorskip("pdfplumber")

from app.application import conciliacion_inventario as app_conc  # noqa: E402
from app.storage.postgres.conciliaciones import (  # noqa: E402
    PostgresConciliacionesRepository,
)
from scripts import carga_entorno  # noqa: E402
from scripts import conciliacion_inventario as herramienta  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures.recuento_pdf import fila, pdf_recuento  # noqa: E402
from tests.postgres.test_conciliacion_aplicar_postgres import (  # noqa: E402
    MOTIVO_MANUAL,
    _carga_inicial,
    entorno,
)
from tests.postgres.test_conciliacion_inventario_postgres import (  # noqa: E402
    _ingreso,
    _ingreso_inicial,
    _productos,
)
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

__all__ = [
    "admin",
    "api",
    "armar",
    "base",
    "catalogo",
    "corpus",
    "entorno",
    "plantilla",
]

pytestmark = pytest.mark.postgres

TOKEN = "token-ficticio"
MARCA = "20261204T120000Z"
RESPALDO = f"uat/{MARCA}"


# --- Entornos ----------------------------------------------------------------


def _entorno_de(url, **cambios):
    partes = urlsplit(url)
    datos = {
        "nombre": "prueba",
        "descripcion": "Base descartable de la prueba",
        "host": "127.0.0.1",
        "puerto": partes.port or 5432,
        "base": partes.path.lstrip("/"),
        "usuario_db": None,
        "rol_servidor": None,
        "remoto": False,
        "exige_respaldo": False,
        "exige_usuario_vinculado": False,
    }
    datos.update(cambios)
    return carga_entorno.Entorno(**datos)


REMOTO = {
    "nombre": "uat-prueba",
    "remoto": True,
    "exige_respaldo": True,
    "exige_usuario_vinculado": True,
    "conciliacion_remota": True,
    "documentos_bucket": "docs-prueba",
    "respaldos_bucket": "resp-prueba",
    "respaldos_prefijo": "uat/",
}


@pytest.fixture
def usar(monkeypatch, base):
    """Fija el entorno que ve la herramienta (la URL es la de la base de la
    prueba, como la daria RMA_CARGA_DATABASE_URL)."""

    def _usar(**cambios):
        e = _entorno_de(base, **cambios)
        monkeypatch.setattr(
            carga_entorno, "leer_entornos", lambda *a: {e.nombre: e}
        )
        monkeypatch.setattr(carga_entorno, "url_del_entorno", lambda: base)
        return e

    return _usar


def _vincular_admin(base, usuario=f.ADMINISTRADOR):
    _ejecutar(
        base,
        "update rma.usuario set auth_user_id = gen_random_uuid() "
        "where codigo = %s and auth_user_id is null",
        (usuario,),
    )


# --- Cloud Storage simulado --------------------------------------------------


class _Respuesta:
    def __init__(self, cuerpo: bytes) -> None:
        self._cuerpo = cuerpo

    def read(self) -> bytes:
        return self._cuerpo

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class GcsFalso:
    """La API JSON de Cloud Storage, en memoria. Exige el token."""

    def __init__(self) -> None:
        self.objetos: dict[tuple[str, str], bytes] = {}
        self.versionado = {"docs-prueba": True, "resp-prueba": True}
        self.subidas: list[tuple[str, str]] = []

    def _error(self, url, codigo):
        return urllib.error.HTTPError(url, codigo, "falso", {}, None)

    def __call__(self, pedido, timeout=None):
        assert pedido.get_header("Authorization") == f"Bearer {TOKEN}"
        url = urlsplit(pedido.full_url)
        consulta = dict(parse_qsl(url.query))
        partes = url.path.split("/")
        if url.path.startswith("/upload/"):
            clave = (partes[5], consulta["name"])
            if (
                clave in self.objetos
                and consulta.get("ifGenerationMatch") == "0"
            ):
                raise self._error(pedido.full_url, 412)
            self.objetos[clave] = pedido.data
            self.subidas.append(clave)
            return _Respuesta(b"{}")
        bucket = partes[4]
        if len(partes) == 5:
            if bucket not in self.versionado:
                raise self._error(pedido.full_url, 404)
            return _Respuesta(
                json.dumps(
                    {"versioning": {"enabled": self.versionado[bucket]}}
                ).encode()
            )
        clave = (bucket, unquote(partes[6]))
        if clave not in self.objetos:
            raise self._error(pedido.full_url, 404)
        return _Respuesta(self.objetos[clave])

    def respaldo(self, base, *, creado=None, tablas=None, sin=(), alterar=()):
        tablas = tablas or _conteos(base)
        manifiesto = json.dumps(
            {
                "respaldo": {
                    "creado_en": (
                        creado or datetime.now(UTC) - timedelta(hours=1)
                    ).isoformat(),
                    "tablas": tablas,
                }
            }
        ).encode()
        archivos = {
            "manifiesto.json": manifiesto,
            "rma.dump.age": b"rma cifrado ficticio",
            "auth.dump.age": b"auth cifrado ficticio",
        }
        sumas = "".join(
            f"{hashlib.sha256(v).hexdigest()}  {k}\n"
            for k, v in archivos.items()
        )
        archivos["SHA256SUMS"] = sumas.encode()
        for nombre, datos in archivos.items():
            if nombre in sin:
                continue
            if nombre in alterar:
                datos = datos + b"alterado"
            self.objetos[("resp-prueba", f"{RESPALDO}/{nombre}")] = datos


def _conteos(base) -> dict:
    return {
        t: _sql(base, f"select count(*) from rma.{t}")[0][0]  # noqa: S608
        for t in herramienta.TABLAS_INVENTARIO
    }


# --- Ejecucion y estado ------------------------------------------------------


def _estado(base) -> tuple:
    """Todo lo que CONC-0000 no puede cambiar (libro y saldos) y lo que
    escribe (conciliacion, lineas, vinculos y auditoria)."""
    return _sql(
        base,
        """
        select
          (select md5(string_agg(m::text, ',' order by m.id))
             from rma.movimiento_inventario m),
          (select md5(string_agg(i.clave || ':' || i.stock_fisico || ':'
                                 || i.stock_reservado, ',' order by i.clave))
             from rma.insumo i),
          (select count(*) from rma.conciliacion_inventario),
          (select count(*) from rma.conciliacion_inventario_linea),
          (select count(*) from rma.conciliacion_inventario_movimiento),
          (select count(*) from rma.accion_usuario
            where operacion = 'AUTORIZAR_CARGA_INICIAL_INVENTARIO'),
          (select count(*) from rma.inventario_exclusion)
        """,
    )[0]


def _sin_cambios_en_libro_y_saldos(antes, despues):
    assert despues[:2] == antes[:2]


class Corrida:
    def __init__(self, base, tmp_path, pdf, corte, gcs=None):
        self.base = base
        self.tmp = tmp_path
        self.pdf = pdf
        self.corte = corte
        self.gcs = gcs or GcsFalso()

    def comunes(self, usuario=f.ADMINISTRADOR, corte=None):
        return [
            "--entorno",
            self.entorno,
            "--pdf",
            str(self.pdf),
            "--usuario",
            usuario,
            "--corte",
            corte or self.corte.isoformat(),
            "--motivo",
            MOTIVO_MANUAL,
        ]

    def main(self, argv):
        return herramienta.main(argv, token=lambda: TOKEN, abrir=self.gcs)

    def vista(self, **kw) -> dict:
        informe = self.tmp / "plan.json"
        assert (
            self.main(
                [
                    "carga-inicial",
                    *self.comunes(**kw),
                    "--informe",
                    str(informe),
                ]
            )
            == 0
        )
        return json.loads(informe.read_text(encoding="utf-8"))

    def registrar(
        self, huella, *, extra=(), sha256=None, respaldo=RESPALDO, **kw
    ):
        informe = self.tmp / "resultado.json"
        argv = [
            herramienta.REGISTRAR,
            *self.comunes(**kw),
            "--sha256",
            sha256 or hashlib.sha256(self.pdf.read_bytes()).hexdigest(),
            "--huella",
            huella,
            "--autorizacion",
            "AUT-PRUEBA-E5B1",
            "--respaldo",
            respaldo,
            "--informe",
            str(informe),
            *extra,
        ]
        codigo = self.main(argv)
        resultado = (
            json.loads(informe.read_text(encoding="utf-8"))
            if codigo == 0
            else None
        )
        if informe.exists():
            informe.unlink()
        return codigo, resultado


def _local(corrida):
    corrida.entorno = "prueba"
    return ["--almacen-dir", str(corrida.tmp / "almacen")]


def _remoto(corrida):
    corrida.entorno = "uat-prueba"
    return ["--confirmar", "uat-prueba/registrar-carga-inicial"]


def _preparar(base, cliente, app, tmp_path, filas_extra=()):
    corte, referencia, filas = _carga_inicial(base, cliente, app)
    pdf = tmp_path / "recuento.pdf"
    pdf.write_bytes(pdf_recuento([*filas, *filas_extra], generado=None))
    return corte, referencia, pdf


# --- Carga inicial y movimientos posteriores ---------------------------------


def test_sin_movimientos_posteriores_registra_sin_tocar_libro_ni_saldos(
    entorno, base, tmp_path, usar
):
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    usar()
    corrida = Corrida(base, tmp_path, pdf, corte)
    extra = _local(corrida)
    plan = corrida.vista()
    assert plan["aplicable"], plan["excepciones"]
    situacion = plan["reconstruccion_al_corte"]
    assert situacion["ingresos_iniciales_vinculados"] == 2
    assert (
        situacion["unidades_contadas"]
        == situacion["unidades_teoricas_al_corte"]
        == situacion["unidades_actuales"]
    )
    antes = _estado(base)
    codigo, resultado = corrida.registrar(plan["huella"], extra=extra)
    assert codigo == 0
    assert (resultado["codigo"], resultado["movimientos"]) == ("CONC-0000", 2)
    despues = _estado(base)
    _sin_cambios_en_libro_y_saldos(antes, despues)
    conciliaciones, lineas, vinculos, auditorias, _ = despues[2:]
    assert (conciliaciones, vinculos, auditorias) == (1, 2, 1)
    assert lineas == len(plan["lineas"])


def test_con_consumos_reservas_ajustes_e_ingresos_posteriores(
    catalogo, entorno, base, tmp_path, usar
):
    """El recuento es del corte; despues hubo una Orden que reservo y
    consumio, otra que solo reservo, un ajuste negativo y un ingreso comun.
    CONC-0000 reconstruye el stock al corte (D = 0 en todo) y no confunde el
    stock actual con el inicial."""
    _, _, acme, beta, _ = catalogo
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    # Despues del corte:
    orden = _orden(cliente)
    f.ok(_elegir(cliente, orden, acme))
    ejecucion = _iniciar(cliente, orden)
    f.ok(
        cliente.post(
            f"/api/orders/{orden}/executions/{ejecucion}/complete",
            json={
                "usuario_id": f.TECNICO,
                "insumos_utilizados": [
                    {"insumo_id": acme, "cantidad": "1"},
                    {"insumo_id": f.INSUMO_BATERIA, "cantidad": "1"},
                ],
            },
        )
    )
    otra = _orden(cliente)
    f.ok(_elegir(cliente, otra, beta))
    _iniciar(cliente, otra)  # reserva beta y una bateria
    f.ok(
        cliente.post(
            "/api/inventory/INS-CI-1/adjustments",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "diferencia": "-2",
                "motivo": "Rotura ficticia",
                "confirmado": True,
            },
        )
    )
    _ingreso(cliente, "INS-CI-2", 5, referencia="FC-FICTICIA-1")
    usar()
    corrida = Corrida(base, tmp_path, pdf, corte)
    extra = _local(corrida)
    plan = corrida.vista()
    assert plan["aplicable"], plan["excepciones"]
    situacion = plan["reconstruccion_al_corte"]
    # El stock de hoy no es el del recuento: lo explican los posteriores.
    contadas = Decimal(situacion["unidades_contadas"])
    actuales = Decimal(situacion["unidades_actuales"])
    efecto = Decimal(situacion["efecto_de_los_movimientos_posteriores"])
    assert contadas == Decimal(situacion["unidades_teoricas_al_corte"])
    assert actuales != contadas
    assert actuales == contadas + efecto
    assert efecto == Decimal(-1 - 1 - 2 + 5)  # acme, bateria, ajuste, ingreso
    assert situacion["productos_con_diferencia"] == 0
    antes = _estado(base)
    reservas = _sql(
        base, "select clave, stock_reservado from rma.insumo order by clave"
    )
    codigo, resultado = corrida.registrar(plan["huella"], extra=extra)
    assert (codigo, resultado["codigo"]) == (0, "CONC-0000")
    _sin_cambios_en_libro_y_saldos(antes, _estado(base))
    assert reservas == _sql(
        base, "select clave, stock_reservado from rma.insumo order by clave"
    )
    assert _sql(
        base, "select bool_and(concilia) from rma.v_conciliacion_inventario"
    ) == [(True,)]


def test_productos_creados_despues_del_corte_y_pendientes_incorporados(
    entorno, base, tmp_path, usar
):
    """Un producto nuevo (no esta en el recuento) con un ingreso comun: su
    teorico al corte es 0. Un pendiente del recuento incorporado despues con
    su ingreso INV-INICIAL (el camino correcto): se vincula, aunque despues
    se haya consumido. El mismo pendiente cargado con un ingreso comun:
    bloquea (duplicaria el saldo)."""
    app, cliente, _ = entorno
    corte, referencia, _ = _carga_inicial(base, cliente, app)
    _productos(base, "INS-NUEVO", "INS-PEND-1", "INS-PEND-2")
    _ingreso(cliente, "INS-NUEVO", 3, referencia="FC-FICTICIA-2")
    _ingreso_inicial(cliente, "INS-PEND-1", 5, referencia)
    f.ok(
        cliente.post(
            "/api/inventory/INS-PEND-1/adjustments",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "diferencia": "-1",
                "motivo": "Consumo ficticio",
                "confirmado": True,
            },
        )
    )
    _ingreso(cliente, "INS-PEND-2", 2, referencia="FC-FICTICIA-3")
    filas = [
        fila(codigo, int(fisico))
        for clave, codigo, fisico in _sql(
            base,
            "select clave, codigo, stock_fisico from rma.insumo "
            "where clave not in ('INS-NUEVO', 'INS-PEND-1', 'INS-PEND-2') "
            "order by clave",
        )
    ]
    usar()

    def correr(extra_filas):
        pdf = tmp_path / "recuento.pdf"
        pdf.write_bytes(pdf_recuento([*filas, *extra_filas], generado=None))
        corrida = Corrida(base, tmp_path, pdf, corte)
        corrida.entorno = "prueba"
        return corrida

    mal = correr(
        [fila("TST-INS-PEND-1", 5), fila("TST-INS-PEND-2", 2)]
    ).vista()
    inconsistentes = [
        e
        for e in mal["excepciones"]
        if e["codigo"] == "CARGA_INICIAL_INCONSISTENTE"
    ]
    assert [e["producto"] for e in inconsistentes] == ["INS-PEND-2"]
    assert not mal["aplicable"]

    # Sin el pendiente mal cargado en el recuento (por ejemplo, si se
    # resuelve que no era inventario al corte).
    corrida = correr([fila("TST-INS-PEND-1", 5)])
    extra = _local(corrida)
    plan = corrida.vista()
    # INS-PEND-2: ausente y su ingreso es posterior, asi que su teorico al
    # corte es 0 y no hay diferencia; INS-NUEVO igual.
    assert plan["aplicable"], plan["excepciones"]
    lineas = {x["producto_id"]: x for x in plan["lineas"] if x["producto_id"]}
    assert lineas["INS-NUEVO"]["creado_despues_del_corte"]
    assert (
        lineas["INS-NUEVO"]["teorico_al_corte"],
        lineas["INS-NUEVO"]["diferencia"],
    ) == ("0", "0")
    assert lineas["INS-PEND-1"]["teorico_al_corte"] == "5"
    assert lineas["INS-PEND-1"]["movimientos_vinculados"]
    codigo, resultado = corrida.registrar(plan["huella"], extra=extra)
    assert (codigo, resultado["movimientos"]) == (0, 3)


def test_sku_desconocido_queda_pendiente_y_la_exclusion_conocida_no(
    entorno, base, tmp_path, usar
):
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(
        base,
        cliente,
        app,
        tmp_path,
        filas_extra=[fila("SERV-FICTICIO", 1, nombre="Servicio ficticio")],
    )
    usar()
    corrida = Corrida(base, tmp_path, pdf, corte)
    extra = _local(corrida)
    plan = corrida.vista()
    # DEC-AJ-74: pendiente, no bloquea.
    assert [e["codigo"] for e in plan["excepciones"]] == ["SKU_DESCONOCIDO"]
    assert plan["aplicable"]
    assert plan["reconstruccion_al_corte"]["filas_pendientes"] == 1

    app_conc.crear_exclusion(
        app.state.contexto,
        usuario_id=f.ADMINISTRADOR,
        sku="SERV-FICTICIO",
        motivo="Servicio, no es inventario",
    )
    # Con la exclusion el plan es otro: la vista previa anterior no sirve.
    antes = _estado(base)
    codigo, _ = corrida.registrar(plan["huella"], extra=extra)
    assert codigo == 2
    assert _estado(base) == antes
    plan = corrida.vista()
    assert plan["aplicable"], plan["excepciones"]
    assert plan["excepciones"] == []
    assert plan["reconstruccion_al_corte"]["filas_excluidas"] == 1
    assert plan["reconstruccion_al_corte"]["filas_pendientes"] == 0
    codigo, resultado = corrida.registrar(plan["huella"], extra=extra)
    assert (codigo, resultado["codigo"]) == (0, "CONC-0000")


def test_fechas_efectivas_incorrectas(entorno, base, tmp_path, usar):
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    usar()
    corrida = Corrida(base, tmp_path, pdf, corte)
    corrida.entorno = "prueba"
    antes = _estado(base)
    # Sin zona horaria: ambigua, se rechaza.
    sin_zona = corte.astimezone(UTC).replace(tzinfo=None).isoformat()
    assert (
        corrida.main(["carga-inicial", *corrida.comunes(corte=sin_zona)]) == 2
    )
    # Un dia antes: no es el dia de la referencia INV-INICIAL.
    plan = corrida.vista(corte=(corte - timedelta(days=1)).isoformat())
    assert "CARGA_INICIAL_ORIGEN_INVALIDO" in {
        e["codigo"] for e in plan["excepciones"]
    }
    # En el futuro.
    plan = corrida.vista(corte=(corte + timedelta(days=3)).isoformat())
    assert "CORTE_FUTURO" in {e["codigo"] for e in plan["excepciones"]}
    assert not plan["aplicable"]
    assert _estado(base) == antes


# --- Controles remotos -------------------------------------------------------


def test_remoto_registra_con_respaldo_verificado_y_bucket_versionado(
    entorno, base, tmp_path, usar, capsys
):
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    _vincular_admin(base)
    usar(**REMOTO)
    corrida = Corrida(base, tmp_path, pdf, corte)
    extra = _remoto(corrida)
    plan = corrida.vista()
    assert plan["aplicable"], plan["excepciones"]
    corrida.gcs.respaldo(base)
    codigo, resultado = corrida.registrar(plan["huella"], extra=extra)
    assert (codigo, resultado["codigo"]) == (0, "CONC-0000")
    sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert corrida.gcs.subidas == [
        ("docs-prueba", f"conciliaciones/{sha}.pdf")
    ]
    assert corrida.gcs.objetos[corrida.gcs.subidas[0]] == pdf.read_bytes()
    assert resultado["respaldo_verificado"]["respaldo"] == RESPALDO
    ((respuesta,),) = _sql(
        base,
        "select respuesta from rma.accion_usuario "
        "where operacion = 'AUTORIZAR_CARGA_INICIAL_INVENTARIO'",
    )
    assert respuesta["autorizacion"] == "AUT-PRUEBA-E5B1"
    assert respuesta["archivo_sha256"] == sha
    assert respuesta["huella_plan"] == plan["huella"]
    ejecucion = respuesta["ejecucion"]
    assert ejecucion["entorno"] == "uat-prueba"
    assert ejecucion["respaldo"] == RESPALDO
    assert ejecucion["respaldo_verificado"]["tablas_inventario"]
    assert "@127.0.0.1" in ejecucion["destino"]
    assert TOKEN not in json.dumps(respuesta)
    salida = capsys.readouterr()
    assert TOKEN not in salida.out + salida.err
    assert TOKEN not in json.dumps(resultado)
    # Reintento: ya registrada, sin otra subida ni cambios.
    antes = _estado(base)
    codigo, resultado = corrida.registrar(plan["huella"], extra=extra)
    assert codigo == 2  # el respaldo ya no coincide: hubo una conciliacion
    corrida.gcs.respaldo(base)
    codigo, resultado = corrida.registrar(plan["huella"], extra=extra)
    assert (codigo, resultado["ya_registrada"]) == (0, True)
    assert _estado(base) == antes
    assert len(corrida.gcs.subidas) == 1


def _huella(app, pdf, corte) -> str:
    """La huella real del plan (la de la vista previa), para que un rechazo
    se deba al control que se prueba y no a una huella vieja."""
    return app_conc.previsualizar_carga_inicial(
        app.state.contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=pdf.read_bytes(),
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    ).plan.huella


@pytest.mark.parametrize(
    ("falla", "motivo"),
    [
        ("sin_respaldo", "No existe el respaldo"),
        ("sin_manifiesto", "no tiene manifiesto.json"),
        ("suma_alterada", "rma.dump.age del respaldo"),
        ("viejo", "tiene que ser de las últimas 24 h"),
        ("futuro", "tiene que ser de las últimas 24 h"),
        ("inventario_cambio", "El inventario cambió después del respaldo"),
        ("marca_ajena", "--respaldo tiene que ser uat/"),
        ("sin_versionado", "no tiene versionado (P2-11)"),
    ],
)
def test_remoto_sin_respaldo_valido_o_sin_versionado_no_escribe_nada(
    entorno, base, tmp_path, usar, capsys, falla, motivo
):
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    _vincular_admin(base)
    usar(**REMOTO)
    corrida = Corrida(base, tmp_path, pdf, corte)
    extra = _remoto(corrida)
    gcs = corrida.gcs
    respaldo = RESPALDO
    if falla == "sin_manifiesto":
        gcs.respaldo(base, sin=("manifiesto.json",))
    elif falla == "suma_alterada":
        gcs.respaldo(base, alterar=("rma.dump.age",))
    elif falla == "viejo":
        gcs.respaldo(base, creado=datetime.now(UTC) - timedelta(hours=30))
    elif falla == "futuro":
        gcs.respaldo(base, creado=datetime.now(UTC) + timedelta(hours=2))
    elif falla == "inventario_cambio":
        tablas = _conteos(base)
        tablas["movimiento_inventario"] -= 1
        gcs.respaldo(base, tablas=tablas)
    elif falla == "marca_ajena":
        gcs.respaldo(base)
        respaldo = f"prod/{MARCA}"
    elif falla == "sin_versionado":
        gcs.respaldo(base)
        gcs.versionado["docs-prueba"] = False
    antes = _estado(base)
    capsys.readouterr()
    codigo, _ = corrida.registrar(
        _huella(app, pdf, corte), extra=extra, respaldo=respaldo
    )
    assert codigo == 2
    assert motivo in capsys.readouterr().err
    assert _estado(base) == antes
    assert gcs.subidas == []


@pytest.mark.parametrize(
    ("caso", "motivo"),
    [
        ("entorno_desconocido", "no está en la lista de entornos permitidos"),
        (
            "remoto_no_habilitado",
            "no admite la conciliación por línea de comandos",
        ),
        ("remoto_solo_lectura", "es solo de lectura"),
        ("remoto_sin_buckets", "no tiene bucket de documentos"),
        ("remoto_sin_bucket_de_respaldos", "no tiene bucket de documentos"),
        ("remoto_sin_prefijo_de_respaldos", "no tiene bucket de documentos"),
        (
            "remoto_sin_respaldo_obligatorio",
            "sin respaldo ni usuario vinculado",
        ),
        ("variables_de_libpq", "variables de libpq en la sesión"),
        ("url_de_otra_base", "no es la base del entorno"),
        ("servidor_con_otro_rol", "responde con el rol"),
        (
            "sin_confirmar",
            "exige --confirmar uat-prueba/registrar-carga-inicial",
        ),
        ("confirmacion_de_otro_entorno", "exige --confirmar uat-prueba/"),
        ("almacen_local_en_remoto", "--almacen-dir no se admite"),
        ("sha256_distinto", "El PDF no coincide con --sha256"),
        ("usuario_no_vinculado", "no tiene una cuenta vinculada"),
        ("usuario_sin_administracion", "no es de Administración"),
        ("local_sin_almacen", "--almacen-dir es obligatorio"),
    ],
)
def test_controles_de_entorno_operador_y_archivo_no_escriben_nada(
    entorno, base, tmp_path, usar, capsys, monkeypatch, caso, motivo
):
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    huella = _huella(app, pdf, corte)
    if caso == "usuario_no_vinculado":
        _ejecutar(
            base,
            "update rma.usuario set auth_user_id = null where codigo = %s",
            (f.ADMINISTRADOR,),
        )
    else:
        _vincular_admin(base)
    cambios = dict(REMOTO)
    if caso == "remoto_no_habilitado":
        cambios["conciliacion_remota"] = False
    elif caso == "remoto_solo_lectura":
        cambios["solo_lectura"] = True
    elif caso == "remoto_sin_buckets":
        cambios["documentos_bucket"] = None
    elif caso == "remoto_sin_bucket_de_respaldos":
        cambios["respaldos_bucket"] = None
    elif caso == "remoto_sin_prefijo_de_respaldos":
        cambios["respaldos_prefijo"] = None
    elif caso == "remoto_sin_respaldo_obligatorio":
        cambios["exige_respaldo"] = False
    elif caso == "variables_de_libpq":
        monkeypatch.setenv("PGOPTIONS", "-c statement_timeout=0")
    elif caso == "url_de_otra_base":
        cambios["base"] = "otra_base"
    elif caso == "servidor_con_otro_rol":
        cambios["rol_servidor"] = "rma_api"
    elif caso == "local_sin_almacen":
        cambios = {}
    usar(**cambios)
    corrida = Corrida(base, tmp_path, pdf, corte)
    corrida.entorno = "uat-prueba" if cambios else "prueba"
    corrida.gcs.respaldo(base)
    extra = ["--confirmar", "uat-prueba/registrar-carga-inicial"]
    sha256 = None
    usuario = f.ADMINISTRADOR
    if caso == "entorno_desconocido":
        corrida.entorno = "produccion"
    elif caso == "sin_confirmar":
        extra = []
    elif caso == "confirmacion_de_otro_entorno":
        extra = ["--confirmar", "uat/registrar-carga-inicial"]
    elif caso == "almacen_local_en_remoto":
        extra = [*extra, "--almacen-dir", str(tmp_path / "almacen")]
    elif caso == "sha256_distinto":
        sha256 = "0" * 64
    elif caso == "usuario_sin_administracion":
        usuario = f.TECNICO
        _vincular_admin(base, usuario)
    elif caso == "local_sin_almacen":
        extra = []
    antes = _estado(base)
    capsys.readouterr()
    codigo, _ = corrida.registrar(
        huella, extra=extra, sha256=sha256, usuario=usuario
    )
    assert codigo == 2
    assert motivo in capsys.readouterr().err
    assert _estado(base) == antes
    assert corrida.gcs.subidas == []
    assert not (tmp_path / "almacen").exists()


# --- Transaccion y vista previa ----------------------------------------------


def test_una_falla_dentro_de_la_transaccion_no_deja_nada(
    entorno, base, tmp_path, usar, monkeypatch, capsys
):
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    usar()
    corrida = Corrida(base, tmp_path, pdf, corte)
    extra = _local(corrida)
    plan = corrida.vista()
    antes = _estado(base)

    def falla(*_a, **_k):
        raise RuntimeError("falla simulada al auditar")

    monkeypatch.setattr(PostgresConciliacionesRepository, "auditar", falla)
    capsys.readouterr()
    codigo, _ = corrida.registrar(plan["huella"], extra=extra)
    assert codigo == 1
    error = capsys.readouterr().err
    assert "RuntimeError (sin detalle" in error
    assert "falla simulada" not in error
    assert _estado(base) == antes
    monkeypatch.undo()
    usar()
    codigo, resultado = corrida.registrar(plan["huella"], extra=extra)
    assert (codigo, resultado["codigo"]) == (0, "CONC-0000")


def test_la_vista_previa_no_escribe_nada_ni_en_el_bucket(
    entorno, base, tmp_path, usar
):
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    _vincular_admin(base)
    usar(**REMOTO)
    corrida = Corrida(base, tmp_path, pdf, corte)
    corrida.entorno = "uat-prueba"
    antes = _sql(
        base,
        "select (select count(*) from rma.accion_usuario), "
        "(select count(*) from rma.cambio_configuracion), "
        "(select max(actualizado_en) "
        "from rma.conciliacion_inventario_cerrojo)",
    )
    estado = _estado(base)
    for _ in range(2):
        corrida.vista()
    assert _estado(base) == estado
    assert (
        _sql(
            base,
            "select (select count(*) from rma.accion_usuario), "
            "(select count(*) from rma.cambio_configuracion), "
            "(select max(actualizado_en) "
            "from rma.conciliacion_inventario_cerrojo)",
        )
        == antes
    )
    assert corrida.gcs.subidas == []


# --- Revision independiente: huecos cubiertos --------------------------------


def test_remoto_con_otra_huella_no_sube_el_pdf(
    entorno, base, tmp_path, usar, capsys
):
    """Un plan cambiado (o una huella equivocada) se detecta antes de
    guardar: el PDF no queda en el bucket."""
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    _vincular_admin(base)
    usar(**REMOTO)
    corrida = Corrida(base, tmp_path, pdf, corte)
    extra = _remoto(corrida)
    corrida.gcs.respaldo(base)
    antes = _estado(base)
    capsys.readouterr()
    codigo, _ = corrida.registrar("e" * 64, extra=extra)
    assert codigo == 2
    assert "no es el de --huella" in capsys.readouterr().err
    assert corrida.gcs.subidas == []
    assert _estado(base) == antes


def test_una_configuracion_cambiada_sin_cambiar_filas_exige_otro_respaldo(
    entorno, base, tmp_path, usar, capsys
):
    """Modificar una exclusion no cambia la cantidad de exclusiones, pero
    queda auditado: el respaldo ya no corresponde."""
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(
        base,
        cliente,
        app,
        tmp_path,
        filas_extra=[fila("SERV-FICTICIO", 1, nombre="Servicio ficticio")],
    )
    exclusion = app_conc.crear_exclusion(
        app.state.contexto,
        usuario_id=f.ADMINISTRADOR,
        sku="SERV-FICTICIO",
        motivo="Servicio, no es inventario",
    )
    _vincular_admin(base)
    usar(**REMOTO)
    corrida = Corrida(base, tmp_path, pdf, corte)
    extra = _remoto(corrida)
    corrida.gcs.respaldo(base)
    app_conc.modificar_exclusion(
        app.state.contexto,
        usuario_id=f.ADMINISTRADOR,
        exclusion_id=exclusion["id"],
        motivo="Servicio técnico, no es inventario",
    )
    plan = corrida.vista()
    assert plan["aplicable"], plan["excepciones"]
    antes = _estado(base)
    capsys.readouterr()
    codigo, _ = corrida.registrar(plan["huella"], extra=extra)
    assert codigo == 2
    assert "cambio_configuracion" in capsys.readouterr().err
    assert _estado(base) == antes
    assert corrida.gcs.subidas == []


def test_los_conteos_se_repiten_dentro_de_la_transaccion(entorno, base):
    """Si algo cambio entre la verificacion del respaldo y la transaccion,
    el caso de uso lo detecta con el cerrojo tomado y no registra nada."""
    app, cliente, _ = entorno
    contexto = app.state.contexto
    corte, _, filas = _carga_inicial(base, cliente, app)
    contenido = pdf_recuento(filas, generado=None)
    plan = app_conc.previsualizar_carga_inicial(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=contenido,
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    ).plan
    esperados = contexto.conciliaciones.conteos_inventario()
    esperados["movimiento_inventario"] -= 1  # el respaldo tenia uno menos
    preparado = app_conc.preparar_recuento(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=contenido,
        nombre_archivo="inventario.pdf",
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    )
    antes = _estado(base)
    with pytest.raises(app_conc.RecuentoInvalidoError) as error:
        app_conc.registrar_carga_inicial(
            contexto,
            preparado,
            huella_plan=plan.huella,
            autorizacion="AUT-PRUEBA",
            conteos_esperados=esperados,
        )
    assert error.value.codigo == "RESPALDO_DESACTUALIZADO"
    assert _estado(base) == antes
    esperados["movimiento_inventario"] += 1
    resultado = app_conc.registrar_carga_inicial(
        contexto,
        preparado,
        huella_plan=plan.huella,
        autorizacion="AUT-PRUEBA",
        conteos_esperados=esperados,
    )
    assert resultado.codigo == "CONC-0000"
