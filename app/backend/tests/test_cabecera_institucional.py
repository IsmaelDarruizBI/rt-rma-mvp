"""VAL-40 (DEC-AJ-50): cabecera institucional de los comprobantes PDF.

- Lo emitido antes (sin ``contenido.plantilla``) se dibuja con los mismos
  bytes que antes de VAL-40: los documentos historicos no cambian.
- Lo emitido desde VAL-40 lleva la cabecera institucional: nombre (o logo),
  datos de la empresa solo si estan cargados, el comprobante a la derecha y
  el panel de Cliente y Equipo.
- El logo, si se deja el archivo, se usa tal cual (JPEG o PNG).
"""

import hashlib
import re
import struct
import tempfile
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.application.documentos_pdf as documentos_pdf
from app.application.documentos_pdf import pdf_comprobante_autorizacion
from app.core import marca
from app.core.config import Settings
from app.core.pdf import ImagenNoSoportadaError, imagen_desde_archivo
from app.domain.models import (
    PLANTILLA_INSTITUCIONAL,
    DocumentosOrden,
    OrdenReparacion,
)
from app.main import create_app
from app.services.documentos import mismo_contenido, registrar_documento
from tests.fixtures import api_salidas as f
from tests.test_pdf import ARGENTINA, FECHA, _documento

# SHA-256 del PDF de ``_documento(n)`` con el codigo anterior a VAL-40
# (commit 3e598b0). Si cambian, cambio un documento ya emitido.
HUELLAS_ANTERIORES = {
    3: "61b3cd6ca027562bbf41a536e8abead012141f6feb7946112f87708828362691",
    40: "56b89424c6cc245b7cd5292d9a4fa830618624b81ff0bdfe8a5e91afc0097345",
}


def _institucional(documento, **empresa):
    contenido = documento.contenido.model_copy(
        update={
            "empresa": documento.contenido.empresa.model_copy(update=empresa),
            "plantilla": PLANTILLA_INSTITUCIONAL,
        }
    )
    return documento.model_copy(update={"contenido": contenido})


def _texto(pdf: bytes) -> str:
    # Las imagenes son binarias: lo que no es WinAnsi no importa aca.
    return pdf.decode("cp1252", errors="replace")


def _png(ancho, alto, color, filas, *, paleta=b"", trns=b"") -> bytes:
    def bloque(tipo, datos):
        return (
            struct.pack(">I", len(datos))
            + tipo
            + datos
            + struct.pack(">I", zlib.crc32(tipo + datos) & 0xFFFFFFFF)
        )

    crudo = b"".join(b"\x00" + fila for fila in filas)
    partes = [
        bloque(
            b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, color, 0, 0, 0)
        )
    ]
    if paleta:
        partes.append(bloque(b"PLTE", paleta))
    if trns:
        partes.append(bloque(b"tRNS", trns))
    partes += [bloque(b"IDAT", zlib.compress(crudo)), bloque(b"IEND", b"")]
    return b"\x89PNG\r\n\x1a\n" + b"".join(partes)


# --- Documentos historicos ---------------------------------------------------


@pytest.mark.parametrize("cantidad", sorted(HUELLAS_ANTERIORES))
def test_lo_emitido_antes_se_dibuja_con_los_mismos_bytes(cantidad):
    documento = _documento(cantidad)
    assert documento.contenido.plantilla is None

    pdf = pdf_comprobante_autorizacion(documento, zona_horaria=ARGENTINA)

    assert hashlib.sha256(pdf).hexdigest() == HUELLAS_ANTERIORES[cantidad]
    assert b"SERVICIO T" not in pdf
    assert b"/XObject" not in pdf


# --- Plantilla institucional -------------------------------------------------


def test_la_cabecera_institucional_con_solo_el_nombre():
    pdf = pdf_comprobante_autorizacion(
        _institucional(_documento(2)), zona_horaria=ARGENTINA
    )
    texto = _texto(pdf)

    assert "/MediaBox [0 0 595" in texto
    assert "(ROSARIO TECNO) Tj" in texto
    assert "(SERVICIO TÉCNICO) Tj" in texto
    assert "(Orden OR-000001) Tj" in texto
    assert "(N.º OR-000001-AUT-01 · versión 1) Tj" in texto
    assert "(Emisión: 15/10/2026 11:30) Tj" in texto
    # El panel de Cliente y Equipo.
    assert "(CLIENTE) Tj" in texto
    assert "(Ana \\(prueba\\)) Tj" in texto
    assert "(sin DNI) Tj" in texto
    assert "(EQUIPO) Tj" in texto
    assert "(Falla declarada: No carga.) Tj" in texto
    # Sin datos cargados no se inventan.
    assert "CUIT" not in texto
    assert "Horario" not in texto
    assert "Tel. " not in texto.split("(CLIENTE) Tj")[0]
    # El acento: el violeta institucional provisional (#6D28D9), en relleno.
    assert "0.43 0.16 0.85 rg" in texto
    assert "0.94 0.43 0.12" not in texto
    # Los trabajos, el total y la leyenda no cambian.
    assert "(2. Cambio de bateria \\(trabajo 2\\)) Tj" in texto
    assert "$ 2.000,00" in texto
    assert "(No es un comprobante de pago.) Tj" in texto


def test_los_datos_de_la_empresa_cargados_se_muestran():
    pdf = pdf_comprobante_autorizacion(
        _institucional(
            _documento(1),
            razon_social="Razon social de ejemplo",
            cuit="00-00000000-0",
            direccion="Domicilio de ejemplo 1",
            telefono="0000",
            email="a@b.invalid",
            horario="9 a 18",
        ),
        zona_horaria=ARGENTINA,
    )
    texto = _texto(pdf)

    for linea in (
        "Razon social de ejemplo",
        "CUIT 00-00000000-0",
        "Domicilio de ejemplo 1",
        "Tel. 0000 · a@b.invalid",
        "Horario: 9 a 18",
    ):
        assert f"({linea}) Tj" in texto


def test_un_nombre_largo_no_se_corta():
    nombre = "Rosario Tecno Servicio Tecnico Integral Sucursal Centro Ejemplo"
    pdf = pdf_comprobante_autorizacion(
        _institucional(_documento(1), nombre=nombre), zona_horaria=ARGENTINA
    )
    texto = _texto(pdf)

    palabras = nombre.upper().split()
    lineas = re.findall(r"\((.*?)\) Tj", texto)
    # Cada palabra del nombre aparece en alguna linea del logotipo.
    assert all(
        any(palabra in linea for linea in lineas) for palabra in palabras
    )


def test_sin_observacion_dice_sin_observaciones():
    documento = _documento(1)
    equipo = documento.contenido.equipo.model_copy(
        update={"falla_reportada": ""}
    )
    documento = documento.model_copy(
        update={
            "contenido": documento.contenido.model_copy(
                update={"equipo": equipo}
            )
        }
    )

    texto = _texto(
        pdf_comprobante_autorizacion(
            _institucional(documento), zona_horaria=ARGENTINA
        )
    )

    assert "(Falla declarada: sin observaciones) Tj" in texto


def test_un_equipo_rt_muestra_el_sector_y_su_gestion():
    documento = _documento(1)
    contenido = documento.contenido.model_copy(
        update={"cliente": None, "referencia_rt": "RT-123"}
    )
    documento = documento.model_copy(update={"contenido": contenido})

    texto = _texto(
        pdf_comprobante_autorizacion(
            _institucional(documento), zona_horaria=ARGENTINA
        )
    )

    assert "(SECTOR SOLICITANTE) Tj" in texto
    assert "(Equipos RT) Tj" in texto
    assert "(Gestión RT) Tj" in texto
    assert "(RT-123) Tj" in texto
    assert "(CLIENTE) Tj" not in texto


def test_mismo_snapshot_mismo_pdf_institucional():
    documento = _institucional(_documento(30))

    primero = pdf_comprobante_autorizacion(documento, zona_horaria=ARGENTINA)

    assert primero == pdf_comprobante_autorizacion(
        documento, zona_horaria=ARGENTINA
    )
    paginas = _texto(primero).count("/Type /Page ")
    assert paginas > 1
    assert f"Página {paginas} de {paginas}" in _texto(primero)


# --- Logo --------------------------------------------------------------------


def test_con_logo_se_dibuja_la_imagen_y_no_el_nombre(monkeypatch):
    rojo = bytes((200, 20, 20, 255))
    transparente = bytes((0, 0, 0, 0))
    logo = imagen_desde_archivo(_png(4, 2, 6, [rojo * 4, transparente * 4]))
    monkeypatch.setattr(documentos_pdf, "logo_oficial", lambda: logo)

    texto = _texto(
        pdf_comprobante_autorizacion(
            _institucional(_documento(1)), zona_horaria=ARGENTINA
        )
    )

    assert "/XObject << /Im1" in texto
    assert "/Subtype /Image" in texto
    assert "/SMask" in texto
    assert "/Im1 Do" in texto
    assert "(ROSARIO TECNO) Tj" not in texto


def test_el_logo_se_toma_del_directorio_de_marca():
    directorio = Path(tempfile.mkdtemp(prefix="marca-"))
    assert marca.logo_oficial.__wrapped__(directorio) is None

    (directorio / "logo.png").write_bytes(_png(1, 1, 0, [b"\x80"]))

    logo = marca.logo_oficial.__wrapped__(directorio)
    assert logo is not None
    assert (logo.ancho_px, logo.alto_px, logo.espacio) == (1, 1, "DeviceGray")


def test_png_rgba_separa_la_transparencia():
    imagen = imagen_desde_archivo(
        _png(2, 1, 6, [bytes((1, 2, 3, 10, 4, 5, 6, 20))])
    )

    assert (imagen.ancho_px, imagen.alto_px, imagen.espacio) == (
        2,
        1,
        "DeviceRGB",
    )
    assert zlib.decompress(imagen.datos) == bytes((1, 2, 3, 4, 5, 6))
    assert zlib.decompress(imagen.alfa) == bytes((10, 20))


def test_png_con_paleta_y_transparencia():
    imagen = imagen_desde_archivo(
        _png(
            2,
            1,
            3,
            [bytes((0, 1))],
            paleta=bytes((255, 0, 0, 0, 0, 255)),
            trns=bytes((0,)),
        )
    )

    assert zlib.decompress(imagen.datos) == bytes((255, 0, 0, 0, 0, 255))
    assert zlib.decompress(imagen.alfa) == bytes((0, 255))


def test_png_con_filtros_sub_y_up():
    # Fila 1 con filtro Sub (1), fila 2 con filtro Up (2), en gris.
    crudo = b"\x01" + bytes((10, 5)) + b"\x02" + bytes((1, 1))

    def bloque(tipo, datos):
        return (
            struct.pack(">I", len(datos))
            + tipo
            + datos
            + struct.pack(">I", zlib.crc32(tipo + datos) & 0xFFFFFFFF)
        )

    png = (
        b"\x89PNG\r\n\x1a\n"
        + bloque(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 0, 0, 0, 0))
        + bloque(b"IDAT", zlib.compress(crudo))
        + bloque(b"IEND", b"")
    )

    imagen = imagen_desde_archivo(png)

    assert zlib.decompress(imagen.datos) == bytes((10, 15, 11, 16))
    assert imagen.alfa is None


def test_jpeg_lee_el_tamano_sin_reescribirlo():
    # Un JPEG minimo: SOI, SOF0 (8 bits, 30x20, 3 componentes), EOI.
    sof = (
        b"\xff\xc0"
        + struct.pack(">HBHHB", 17, 8, 20, 30, 3)
        + b"\x01\x11\x00" * 3
    )
    jpeg = b"\xff\xd8" + sof + b"\xff\xd9"

    imagen = imagen_desde_archivo(jpeg)

    assert (imagen.ancho_px, imagen.alto_px, imagen.espacio) == (
        30,
        20,
        "DeviceRGB",
    )
    assert imagen.filtro == "DCTDecode"
    assert imagen.datos == jpeg


def test_otros_formatos_no_se_admiten():
    with pytest.raises(ImagenNoSoportadaError):
        imagen_desde_archivo(b"GIF89a")
    with pytest.raises(ImagenNoSoportadaError):
        # PNG de 16 bits.
        imagen_desde_archivo(
            b"\x89PNG\r\n\x1a\n"
            + struct.pack(">I", 13)
            + b"IHDR"
            + struct.pack(">IIBBBBB", 1, 1, 16, 0, 0, 0, 0)
            + b"\x00" * 4
        )


# --- Emision -----------------------------------------------------------------


def test_lo_que_se_emite_ahora_lleva_la_plantilla_institucional():
    datos = Path(tempfile.mkdtemp(prefix="val40-"))
    f.sembrar(datos)
    app = create_app(Settings(data_dir=datos, fotos_dir=datos / "fotos"))
    with TestClient(app) as cliente:
        orden_id = f.crear(cliente)
        f.agregar(cliente, orden_id)
        f.generar_ingreso(cliente, orden_id)
        orden = app.state.contexto.ordenes.obtener(orden_id)
        documentos = cliente.get(f"/api/orders/{orden_id}/documents")

    emitidos = orden.documentos.emitidos
    assert emitidos
    assert {d.contenido.plantilla for d in emitidos} == {
        PLANTILLA_INSTITUCIONAL
    }
    assert documentos.status_code == 200
    salida = documentos.json()["emitidos"]
    assert salida
    assert {d["contenido"]["plantilla"] for d in salida} == {
        PLANTILLA_INSTITUCIONAL
    }


def _orden_con_un_documento(contenido):
    orden = OrdenReparacion.model_construct(
        id="OR-000001",
        documentos=DocumentosOrden(),
        updated_at=FECHA,
    )
    return registrar_documento(
        orden, contenido=contenido, fecha=FECHA, usuario_id="RECEP-001"
    )


def test_un_reintento_no_duplica_el_documento():
    contenido = _documento(1).contenido
    orden, primero, creado = _orden_con_un_documento(contenido)
    assert creado
    assert primero.contenido.plantilla == PLANTILLA_INSTITUCIONAL

    _, segundo, creado = registrar_documento(
        orden, contenido=contenido, fecha=FECHA, usuario_id="RECEP-001"
    )

    assert not creado
    assert segundo.id == primero.id


def test_lo_emitido_antes_no_cambia_de_version_por_la_plantilla():
    """Un documento anterior (sin plantilla) con el mismo contenido sigue
    siendo el vigente: no se emite una version nueva ni pide motivo."""
    contenido = _documento(1).contenido
    orden, primero, _ = _orden_con_un_documento(contenido)
    anterior = primero.model_copy(
        update={
            "contenido": primero.contenido.model_copy(
                update={"plantilla": None}
            )
        }
    )
    orden = orden.model_copy(
        update={"documentos": DocumentosOrden(emitidos=[anterior])}
    )

    _, vigente, creado = registrar_documento(
        orden, contenido=contenido, fecha=FECHA, usuario_id="RECEP-001"
    )

    assert not creado
    assert vigente.id == anterior.id
    assert vigente.contenido.plantilla is None
    assert mismo_contenido(anterior.contenido, contenido)
    otro = contenido.model_copy(update={"orden_id": "OR-000002"})
    assert not mismo_contenido(anterior.contenido, otro)


def test_el_acento_es_uno_solo_en_backend_y_frontend():
    """El violeta institucional (provisional #6D28D9) en un solo lugar de
    cada lado y con el mismo valor."""
    marca_ts = (
        Path(__file__).resolve().parents[2]
        / "frontend/src/features/ordenes-reparacion/marca.ts"
    ).read_text("utf-8")
    assert (
        re.search(r'export const ACENTO = "(#[0-9A-Fa-f]{6})"', marca_ts)[
            1
        ].upper()
        == marca.ACENTO_HEX.upper()
    )
    rgb = tuple(
        round(int(marca.ACENTO_HEX[i : i + 2], 16) / 255, 3) for i in (1, 3, 5)
    )
    assert marca.ACENTO == rgb
