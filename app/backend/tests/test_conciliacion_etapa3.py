"""Conciliacion de inventario, etapa 3 (DEC-AJ-59 a 68), sin base:

- reglas de la fecha efectiva (DEC-AJ-68);
- plan de CONC-0000: origen de los ingresos y coincidencia con el recuento;
- documentos por huella: idempotencia, carreras e integridad;
- lectura del PDF en un proceso aparte (tiempo, caida) y control de todos
  los flujos del documento (fuentes y otros recursos);
- el cuerpo del PDF se corta al pasar el limite aunque no haya
  ``Content-Length``.
"""

import os
import time
import urllib.error
import zlib
from datetime import timedelta
from decimal import Decimal

import pytest

pytest.importorskip("pdfplumber")

from app.integraciones import inventario_pdf  # noqa: E402
from app.integraciones.inventario_pdf import (  # noqa: E402
    CodigoLectura,
    RecuentoIlegibleError,
    leer_recuento_pdf,
    leer_recuento_pdf_aislado,
)
from app.services.conciliacion_inventario import (  # noqa: E402
    ConciliacionPrevia,
    Excepcion,
    IngresoInicial,
    planificar_carga_inicial,
)
from app.storage import (  # noqa: E402
    AlmacenFotosError,
    AlmacenFotosGcs,
    AlmacenFotosMemoria,
    AlmacenObjetoExistenteError,
    AlmacenObjetoInexistenteError,
)
from app.storage.documentos import (  # noqa: E402
    DocumentoAlteradoError,
    DocumentoInexistenteError,
    DocumentoNoDisponibleError,
    DocumentosConciliacion,
    clave_documento,
    huella_sha256,
)
from tests.fixtures.recuento_pdf import (  # noqa: E402
    filas_ficticias,
    pdf_recuento,
)
from tests.test_conciliacion_inventario import (  # noqa: E402
    AHORA,
    CORTE,
    ZONA,
    plan,
    producto,
    recuento,
)

# --- Fecha efectiva (DEC-AJ-68) ----------------------------------------------


def _sin_fecha(leido):
    from dataclasses import replace

    return replace(leido, generado_en=None)


def test_sin_fecha_en_el_pdf_la_fecha_manual_exige_motivo():
    leido = _sin_fecha(recuento(("SKU-A", 1)))
    productos = [producto("A", 1)]
    sin_motivo = plan(leido, productos, generado=None)
    assert [e.codigo for e in sin_motivo.excepciones] == [
        Excepcion.CORTE_SIN_JUSTIFICACION
    ]
    con_motivo = plan(leido, productos, generado=None, motivo="Fecha del acta")
    assert con_motivo.aplicable, con_motivo.excepciones


def test_la_fecha_del_pdf_no_exige_motivo_y_cambiarla_si():
    leido = recuento(("SKU-A", 1))
    productos = [producto("A", 1)]
    assert plan(leido, productos).aplicable
    otra = plan(leido, productos, corte=CORTE - timedelta(minutes=5))
    assert [e.codigo for e in otra.excepciones] == [
        Excepcion.CORTE_SIN_JUSTIFICACION
    ]


# --- CONC-0000 ---------------------------------------------------------------


def ingreso(clave, cantidad, *, movimiento=None, referencia=None, **otros):
    return IngresoInicial(
        movimiento=movimiento or f"MST-{clave}",
        producto_id=clave,
        cantidad=Decimal(cantidad),
        referencia=referencia or "INV-INICIAL-2026-11-30",
        motivo="Saldo inicial del inventario declarado al 2026-11-30",
        registrado_en=otros.pop("registrado_en", CORTE + timedelta(hours=12)),
        **otros,
    )


def carga(leido, productos, ingresos, *, previas=()):
    return planificar_carga_inicial(
        leido,
        corte=CORTE,
        corte_motivo=None,
        generado_en=CORTE,
        productos=productos,
        exclusiones=[],
        previas=list(previas),
        ingresos=ingresos,
        ahora=AHORA,
        zona=ZONA,
    )


def test_carga_inicial_coherente_vincula_sus_ingresos():
    # Los ingresos se registraron despues del corte (M = 7 y 3): con la
    # fecha efectiva del corte, el teorico los incluye y D = 0.
    productos = [
        producto("A", 7, posteriores=7),
        producto("B", 3, posteriores=3),
        producto("C", 0),
    ]
    resultado = carga(
        recuento(("SKU-A", 7), ("SKU-B", 3), ("SKU-C", 0)),
        productos,
        [ingreso("A", 7), ingreso("B", 3)],
    )
    assert resultado.aplicable, resultado.excepciones
    lineas = {x.producto_id: x for x in resultado.lineas}
    assert lineas["A"].movimientos_vinculados == ("MST-A",)
    assert lineas["C"].movimientos_vinculados == ()
    assert {x.diferencia for x in resultado.lineas} == {Decimal(0)}
    assert lineas["A"].teorico_al_corte == 7
    assert lineas["A"].movimientos_posteriores == 0
    assert lineas["A"].fisico_despues == lineas["A"].fisico_antes == 7


def test_carga_inicial_que_no_coincide_con_el_recuento():
    resultado = carga(
        recuento(("SKU-A", 9)),
        [producto("A", 7, posteriores=7)],
        [ingreso("A", 7)],
    )
    assert [e.codigo for e in resultado.excepciones] == [
        Excepcion.CARGA_INICIAL_INCONSISTENTE
    ]
    # Un producto contado sin ingreso de la carga, tambien.
    sin_ingreso = carga(
        recuento(("SKU-A", 7), ("SKU-B", 2)),
        [producto("A", 7, posteriores=7), producto("B", 0)],
        [ingreso("A", 7)],
    )
    assert [e.codigo for e in sin_ingreso.excepciones] == [
        Excepcion.CARGA_INICIAL_INCONSISTENTE
    ]


@pytest.mark.parametrize(
    "ingresos",
    [
        [ingreso("A", 7, referencia="INV-INICIAL-2026-11-29")],
        [ingreso("A", 7, referencia="COMPRA-1")],
        [ingreso("A", 4), ingreso("A", 3, movimiento="MST-A2")],
        [ingreso("A", 7, lote="L-1")],
        [ingreso("Z", 7)],
    ],
    ids=["otro_dia", "otra_referencia", "dos_por_producto", "lote", "otro"],
)
def test_origen_de_los_ingresos(ingresos):
    resultado = carga(
        recuento(("SKU-A", 7)), [producto("A", 7, posteriores=7)], ingresos
    )
    assert Excepcion.CARGA_INICIAL_ORIGEN_INVALIDO in {
        e.codigo for e in resultado.excepciones
    }
    assert not resultado.aplicable


def test_un_solo_evento_de_carga():
    resultado = carga(
        recuento(("SKU-A", 7), ("SKU-B", 3)),
        [producto("A", 7, posteriores=7), producto("B", 3, posteriores=3)],
        [
            ingreso("A", 7),
            ingreso("B", 3, referencia="INV-INICIAL-2026-11-30 "),
        ],
    )
    assert not resultado.aplicable


def test_sin_ingresos_o_con_conciliaciones_previas():
    vacia = carga(recuento(("SKU-A", 0)), [producto("A", 0)], [])
    assert [e.codigo for e in vacia.excepciones] == [
        Excepcion.SIN_CARGA_INICIAL
    ]
    previa = ConciliacionPrevia(
        "CONC-0001", CORTE - timedelta(days=1), "f" * 64
    )
    tarde = carga(
        recuento(("SKU-A", 7)),
        [producto("A", 7)],
        [ingreso("A", 7)],
        previas=[previa],
    )
    assert [e.codigo for e in tarde.excepciones] == [
        Excepcion.CARGA_INICIAL_NO_ES_PRIMERA
    ]
    assert tarde.lineas == []
    misma = ConciliacionPrevia("CONC-0000", CORTE, "a" * 64)
    ya = carga(recuento(("SKU-A", 7)), [producto("A", 7)], [], previas=[misma])
    assert ya.conciliacion_aplicada == "CONC-0000"


def test_un_ingreso_anterior_al_corte_ya_esta_en_el_teorico():
    resultado = carga(
        recuento(("SKU-A", 7)),
        [producto("A", 7)],
        [ingreso("A", 7, registrado_en=CORTE - timedelta(hours=1))],
    )
    assert resultado.aplicable, resultado.excepciones


def test_la_huella_cambia_con_los_ingresos():
    leido = recuento(("SKU-A", 7))
    productos = [producto("A", 7, posteriores=7)]
    uno = carga(leido, productos, [ingreso("A", 7)])
    otro = carga(leido, productos, [ingreso("A", 7, movimiento="MST-X")])
    assert uno.huella != otro.huella


# --- Documentos por huella ---------------------------------------------------


def test_documentos_idempotentes_y_verificados():
    almacen = AlmacenFotosMemoria()
    documentos = DocumentosConciliacion(almacen)
    contenido = b"%PDF-1.4 recuento ficticio"
    clave = documentos.asegurar(contenido)
    assert clave == clave_documento(huella_sha256(contenido))
    assert documentos.asegurar(contenido) == clave
    assert list(almacen.objetos) == [clave]
    assert documentos.obtener_verificado(clave, huella_sha256(contenido)) == (
        contenido
    )
    almacen.objetos[clave] = (b"otro", "application/pdf")
    with pytest.raises(DocumentoAlteradoError):
        documentos.asegurar(contenido)
    with pytest.raises(DocumentoAlteradoError):
        documentos.obtener_verificado(clave, huella_sha256(contenido))
    del almacen.objetos[clave]
    with pytest.raises(DocumentoInexistenteError):
        documentos.obtener_verificado(clave, huella_sha256(contenido))
    with pytest.raises(ValueError):
        documentos.eliminar("ordenes/OR-1/foto.jpg")
    with pytest.raises(ValueError):
        clave_documento("../../x")


class _Carrera(AlmacenFotosMemoria):
    """Otra subida guarda el mismo objeto entre la lectura y la escritura."""

    def guardar(self, clave, contenido, tipo):
        super().guardar(clave, contenido, tipo)
        raise AlmacenObjetoExistenteError("412")


class _Caido(AlmacenFotosMemoria):
    def obtener(self, clave):
        raise AlmacenFotosError("sin red")


def test_documentos_carrera_y_almacenamiento_caido():
    contenido = b"%PDF-1.4 carrera"
    assert DocumentosConciliacion(_Carrera()).asegurar(contenido)
    with pytest.raises(DocumentoNoDisponibleError):
        DocumentosConciliacion(_Caido()).asegurar(contenido)


class _Respuesta:
    def __init__(self, cuerpo):
        self.cuerpo = cuerpo

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return self.cuerpo


def test_cloud_storage_distingue_412_y_404():
    import json

    def abrir(codigo):
        def _abrir(pedido, timeout):
            if "metadata" in pedido.full_url:
                return _Respuesta(
                    json.dumps(
                        {"access_token": "t", "expires_in": 3600}
                    ).encode()
                )
            raise urllib.error.HTTPError(
                pedido.full_url, codigo, "x", {}, None
            )

        return _abrir

    clave = clave_documento("c" * 64)
    with pytest.raises(AlmacenObjetoExistenteError):
        AlmacenFotosGcs("b", abrir=abrir(412)).guardar(clave, b"x", "a/b")
    with pytest.raises(AlmacenObjetoInexistenteError):
        AlmacenFotosGcs("b", abrir=abrir(404)).obtener(clave)
    with pytest.raises(AlmacenFotosError) as error:
        AlmacenFotosGcs("b", abrir=abrir(500)).obtener(clave)
    assert not isinstance(
        error.value,
        (AlmacenObjetoExistenteError, AlmacenObjetoInexistenteError),
    )


# --- Lectura aislada y recursos del PDF --------------------------------------


def test_la_lectura_aislada_da_lo_mismo():
    contenido = pdf_recuento(filas_ficticias(40))
    assert leer_recuento_pdf_aislado(contenido) == leer_recuento_pdf(contenido)


def test_la_lectura_aislada_devuelve_el_rechazo_del_lector():
    contenido = pdf_recuento(filas_ficticias(5), nombre_reporte="Otro")
    with pytest.raises(RecuentoIlegibleError) as error:
        leer_recuento_pdf_aislado(contenido)
    assert error.value.codigo is CodigoLectura.FORMATO_NO_RECONOCIDO


def test_la_lectura_aislada_se_corta_por_tiempo():
    contenido = pdf_recuento(filas_ficticias(40))
    inicio = time.monotonic()
    with pytest.raises(RecuentoIlegibleError) as error:
        leer_recuento_pdf_aislado(
            contenido, max_segundos=0.05, margen_arranque=0
        )
    assert "tiempo" in str(error.value)
    assert time.monotonic() - inicio < 10


def _objetivo_que_muere(conexion, *_):
    os._exit(3)


def test_si_el_proceso_lector_muere_se_rechaza_enseguida():
    contenido = pdf_recuento(filas_ficticias(5))
    inicio = time.monotonic()
    with pytest.raises(RecuentoIlegibleError) as error:
        leer_recuento_pdf_aislado(contenido, _objetivo=_objetivo_que_muere)
    assert "interrumpió" in str(error.value)
    assert time.monotonic() - inicio < 15


def _pdf_con_recurso(
    datos: bytes, *, filtro=b"/Filter /FlateDecode "
) -> bytes:
    """Un PDF minimo con un recurso extra (como una fuente embebida) que
    ninguna pagina dibuja: solo lo ve el control de todos los flujos."""
    flujo = zlib.compress(datos, 9) if b"Flate" in filtro else datos
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Contents 4 0 R >>",
        b"<< /Length 5 >>\nstream\nBT ET\nendstream",
        b"<< /Length %d %s>>\nstream\n" % (len(flujo), filtro)
        + flujo
        + b"\nendstream",
    ]
    salida = b"%PDF-1.4\n"
    posiciones = []
    for numero, objeto in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n" % numero + objeto + b"\nendobj\n"
    xref = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objetos) + 1)
    salida += b"startxref\n%d\n%%%%EOF\n" % xref
    return salida


def test_un_recurso_que_se_descomprime_enorme_se_rechaza():
    bomba = _pdf_con_recurso(b"\0" * (30 * 1024 * 1024))
    assert len(bomba) < 100_000
    inicio = time.monotonic()
    with pytest.raises(RecuentoIlegibleError) as error:
        leer_recuento_pdf(bomba)
    assert "demasiado" in str(error.value)
    assert time.monotonic() - inicio < 5


def test_un_recurso_con_otra_compresion_se_rechaza():
    raro = _pdf_con_recurso(b"abc", filtro=b"/Filter /LZWDecode ")
    with pytest.raises(RecuentoIlegibleError) as error:
        leer_recuento_pdf(raro)
    assert error.value.codigo is CodigoLectura.PDF_ILEGIBLE


def test_muchos_recursos_en_total_se_rechazan(monkeypatch):
    monkeypatch.setattr(inventario_pdf, "MAX_FLUJOS_TOTAL", 1000)
    contenido = pdf_recuento(filas_ficticias(40))
    with pytest.raises(RecuentoIlegibleError):
        leer_recuento_pdf(contenido)


# --- Cuerpo sin Content-Length (QA O-5) --------------------------------------


def test_el_cuerpo_se_corta_aunque_no_declare_su_tamano(tmp_path):
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app
    from tests.fixtures import api_salidas as f

    f.sembrar(tmp_path)
    app = create_app(Settings(data_dir=tmp_path))
    leidos = []

    def trozos():
        for _ in range(12):
            leidos.append(1)
            yield b"0" * (1024 * 1024)

    with TestClient(app) as cliente:
        respuesta = cliente.post(
            "/api/inventory/reconciliations/preview",
            params={"usuario_id": f.ADMINISTRADOR},
            content=trozos(),
            headers={"content-type": "application/pdf"},
        )
    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["error"]["codigo"] == "PDF_ILEGIBLE"
    assert "supera" in respuesta.json()["error"]["mensaje"]


def test_un_solo_lector_a_la_vez(monkeypatch):
    """QA etapa 3, F5: con el lector ocupado, otro pedido espera y despues
    se rechaza con LECTOR_OCUPADO (no arranca otro proceso)."""
    monkeypatch.setattr(inventario_pdf, "ESPERA_LECTOR_SEGUNDOS", 0.1)
    contenido = pdf_recuento(filas_ficticias(3))
    assert inventario_pdf._LECTORES.acquire(timeout=5)
    try:
        with pytest.raises(RecuentoIlegibleError) as error:
            leer_recuento_pdf_aislado(contenido)
    finally:
        inventario_pdf._LECTORES.release()
    assert error.value.codigo is CodigoLectura.LECTOR_OCUPADO
    assert leer_recuento_pdf_aislado(contenido).filas
