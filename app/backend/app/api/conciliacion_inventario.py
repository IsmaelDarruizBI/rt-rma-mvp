"""Conciliacion de inventario con un recuento fisico (DEC-AJ-59 a 68).

    POST /api/inventory/reconciliations/preview
         ?usuario_id=&nombre=&corte=&motivo_corte=
         vista previa del plan completo; no escribe nada
    POST /api/inventory/reconciliations
         ?usuario_id=&nombre=&corte=&motivo_corte=&huella=&recuento_completo=
         aplica la conciliacion completa (Idempotency-Key opcional)
    GET  /api/inventory/reconciliations?usuario_id=
    GET  /api/inventory/reconciliations/{codigo}?usuario_id=
    GET  /api/inventory/reconciliations/{codigo}/movements?usuario_id=
    GET  /api/inventory/reconciliations/{codigo}/document?usuario_id=
    POST /api/inventory/reconciliations/orphan-documents?usuario_id=&aplicar=
    GET  /api/inventory/exclusions?usuario_id=
    POST /api/inventory/exclusions
    PUT  /api/inventory/exclusions/{exclusion_id}

Todo con el permiso «Conciliar el inventario» (INVENTARIO_CONCILIAR). El
cuerpo de la vista previa y de aplicar es el PDF tal cual, sin multipart
(como las fotos y la importacion de precios), de hasta 5 MB: se corta al
pasar el limite, aunque falte ``Content-Length``. ``corte`` es la fecha
efectiva del recuento (ISO 8601; sin zona, hora del negocio); sin el, la de
generacion del PDF. Si difiere de la del PDF, o si el PDF no la tiene,
``motivo_corte`` es obligatorio.

Aplicar exige la ``huella`` del plan revisado y ``recuento_completo=true``
(DEC-AJ-67). Con ``Idempotency-Key``, un reintento devuelve la misma
respuesta sin aplicar nada de nuevo.
"""

import hashlib
import re
from datetime import datetime

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.application.conciliacion_inventario import (
    OPERACION_APLICAR,
    aplicar_conciliacion,
    crear_exclusion,
    detalle_de_conciliacion,
    documento_de_conciliacion,
    limpiar_documentos_huerfanos,
    listar_conciliaciones,
    listar_exclusiones,
    modificar_exclusion,
    movimientos_de_conciliacion,
    preparar_recuento,
    previsualizar_conciliacion,
)
from app.application.medicion_conciliacion import (
    REPETIDA,
    MedicionConciliacion,
)
from app.core import correlacion
from app.integraciones.inventario_pdf import MAX_BYTES
from app.services import permisos
from app.services.conciliacion_inventario import RecuentoInvalidoError

from .dependencias import ContextoDep
from .idempotencia import ClaveDep, con_clave
from .idempotencia import huella as huella_operacion
from .seguridad import exigir_rol

router = APIRouter(prefix="/api/inventory", tags=["inventario"])

_conciliar = [exigir_rol(permisos.INVENTARIO_CONCILIAR)]
_CODIGO = r"^CONC-[0-9]{4,}$"


async def _archivo(request: Request) -> bytes:
    """El PDF crudo, cortando al pasar ``MAX_BYTES`` (QA O-5): primero por
    ``Content-Length`` y despues mientras llega, por si no lo declara.
    Fija tambien la correlacion del pedido para el registro de la lectura
    (``app.core.correlacion``): lo que sigue corre en el mismo contexto."""
    correlacion.fijar(correlacion.desde_encabezados(request.headers))
    declarado = request.headers.get("content-length")
    if declarado and declarado.isdigit() and int(declarado) > MAX_BYTES:
        raise _demasiado_grande()
    datos = bytearray()
    async for trozo in request.stream():
        datos.extend(trozo)
        if len(datos) > MAX_BYTES:
            raise _demasiado_grande()
    return bytes(datos)


def _demasiado_grande() -> RecuentoInvalidoError:
    return RecuentoInvalidoError(
        "PDF_ILEGIBLE",
        f"El archivo supera los {MAX_BYTES // (1024 * 1024)} MB.",
    )


# --- Vista previa y aplicacion -----------------------------------------------


@router.post("/reconciliations/preview", dependencies=_conciliar)
async def post_vista_previa(
    usuario_id: str,
    request: Request,
    contexto: ContextoDep,
    nombre: str | None = Query(default=None, max_length=255),
    corte: datetime | None = None,
    motivo_corte: str | None = Query(default=None, max_length=500),
) -> dict:
    """El plan completo: una linea por producto del universo, por fila
    excluida y por fila pendiente, las excepciones, los indicadores, lo que
    produce la ausencia (DEC-AJ-67) y la huella del plan. ``aplicable`` es
    falso solo con una excepcion ``bloqueante``: las demas dejan sin ajustar
    lo que nombran (DEC-AJ-74)."""
    contenido = await _archivo(request)
    vista = await run_in_threadpool(
        previsualizar_conciliacion,
        contexto,
        usuario_id=usuario_id,
        contenido=contenido,
        nombre_archivo=nombre,
        corte=corte,
        corte_motivo=motivo_corte,
    )
    return vista.json()


@router.post(
    "/reconciliations",
    dependencies=_conciliar,
    status_code=status.HTTP_201_CREATED,
)
async def post_conciliacion(
    usuario_id: str,
    request: Request,
    contexto: ContextoDep,
    huella: str = Query(pattern=r"^[0-9a-f]{64}$"),
    recuento_completo: bool = False,
    nombre: str | None = Query(default=None, max_length=255),
    corte: datetime | None = None,
    motivo_corte: str | None = Query(default=None, max_length=500),
    clave_idempotencia: ClaveDep = None,
):
    """Aplica la conciliacion completa (todo o nada). El PDF se guarda en el
    almacenamiento privado antes de la transaccion; dentro, el plan se
    recalcula y su huella tiene que ser la revisada."""
    contenido = await _archivo(request)
    # B7: la medicion la cierra este endpoint, despues de la transaccion de
    # la clave de idempotencia (los bloqueos se sueltan al confirmar).
    medicion = MedicionConciliacion(OPERACION_APLICAR)
    # Los parametros de la clave no dependen de leer el PDF: un reintento
    # con la clave ya confirmada recibe la respuesta guardada antes de
    # leer, guardar o revalidar nada (QA etapa 3, F8).
    parametros = {
        "archivo": hashlib.sha256(contenido).hexdigest(),
        "corte": corte,
        "motivo_corte": motivo_corte,
        "huella": huella,
        "recuento_completo": recuento_completo,
    }
    registro = contexto.acciones
    if clave_idempotencia is not None and registro is not None:
        guardada = await run_in_threadpool(
            lambda: registro.recuperar(
                operacion=OPERACION_APLICAR,
                usuario_id=usuario_id,
                clave=clave_idempotencia,
                huella=huella_operacion(OPERACION_APLICAR, parametros),
            )
        )
        if guardada is not None:
            medicion.emitir(resultado=REPETIDA)
            return JSONResponse(guardada.cuerpo, status_code=guardada.estado)
    try:
        preparado = await run_in_threadpool(
            preparar_recuento,
            contexto,
            usuario_id=usuario_id,
            contenido=contenido,
            nombre_archivo=nombre,
            corte=corte,
            corte_motivo=motivo_corte,
            medicion=medicion,
        )

        def ejecutar():
            return aplicar_conciliacion(
                contexto,
                preparado,
                huella_plan=huella,
                recuento_completo_confirmado=recuento_completo,
                medicion=medicion,
            ).json()

        respuesta = await run_in_threadpool(
            con_clave,
            contexto,
            clave_idempotencia,
            operacion=OPERACION_APLICAR,
            usuario_id=usuario_id,
            parametros=parametros,
            ejecutar=ejecutar,
            estado=status.HTTP_201_CREATED,
        )
    except BaseException as error:
        medicion.emitir(error=error)
        raise
    if medicion.transaccion_iniciada:
        medicion.marcar("confirmada")
    medicion.emitir()
    return respuesta


# --- Historial ---------------------------------------------------------------


@router.get("/reconciliations", dependencies=_conciliar)
def get_conciliaciones(usuario_id: str, contexto: ContextoDep) -> list[dict]:
    return listar_conciliaciones(contexto, usuario_id=usuario_id)


class LimpiezaRespuesta(BaseModel):
    aplicada: bool
    revisados: int
    referenciados: int
    huerfanos: list[str]
    eliminados: list[str]
    recientes_conservados: list[str]


@router.post("/reconciliations/orphan-documents", dependencies=_conciliar)
def post_limpieza_documentos(
    usuario_id: str, contexto: ContextoDep, aplicar: bool = False
) -> LimpiezaRespuesta:
    """PDF originales que ninguna conciliacion usa. Sin ``aplicar`` solo
    informa; nunca borra los de conciliaciones aplicadas o en curso."""
    resultado = limpiar_documentos_huerfanos(
        contexto, usuario_id=usuario_id, aplicar=aplicar
    )
    return LimpiezaRespuesta(
        aplicada=resultado.aplicada,
        revisados=resultado.revisados,
        referenciados=resultado.referenciados,
        huerfanos=list(resultado.huerfanos),
        eliminados=list(resultado.eliminados),
        recientes_conservados=list(resultado.recientes_conservados),
    )


@router.get("/reconciliations/{codigo}", dependencies=_conciliar)
def get_conciliacion(
    codigo: str, usuario_id: str, contexto: ContextoDep
) -> dict:
    return detalle_de_conciliacion(
        contexto, usuario_id=usuario_id, codigo=_codigo(codigo)
    )


@router.get("/reconciliations/{codigo}/movements", dependencies=_conciliar)
def get_movimientos_conciliacion(
    codigo: str, usuario_id: str, contexto: ContextoDep
) -> list[dict]:
    return movimientos_de_conciliacion(
        contexto, usuario_id=usuario_id, codigo=_codigo(codigo)
    )


@router.get("/reconciliations/{codigo}/document", dependencies=_conciliar)
def get_documento_conciliacion(
    codigo: str, usuario_id: str, contexto: ContextoDep
) -> Response:
    """El PDF original, con su huella verificada."""
    datos, nombre = documento_de_conciliacion(
        contexto, usuario_id=usuario_id, codigo=_codigo(codigo)
    )
    seguro = re.sub(r"[^A-Za-z0-9._-]+", "_", nombre).strip("_") or "recuento"
    if not seguro.lower().endswith(".pdf"):
        seguro += ".pdf"
    return Response(
        content=datos,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{seguro}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _codigo(codigo: str) -> str:
    if not re.fullmatch(_CODIGO, codigo):
        raise RecuentoInvalidoError(
            "CODIGO_INVALIDO", f"{codigo[:20]!r} no es un código CONC-NNNN."
        )
    return codigo


# --- Exclusiones -------------------------------------------------------------


class NuevaExclusion(BaseModel):
    usuario_id: str
    sku: str = Field(min_length=1, max_length=120)
    motivo: str = Field(min_length=1, max_length=500)


class CambioExclusion(BaseModel):
    usuario_id: str
    motivo: str | None = Field(default=None, max_length=500)
    activo: bool | None = None


@router.get("/exclusions", dependencies=_conciliar)
def get_exclusiones(usuario_id: str, contexto: ContextoDep) -> list[dict]:
    return listar_exclusiones(contexto, usuario_id=usuario_id)


@router.post(
    "/exclusions",
    dependencies=_conciliar,
    status_code=status.HTTP_201_CREATED,
)
def post_exclusion(cuerpo: NuevaExclusion, contexto: ContextoDep) -> dict:
    return crear_exclusion(
        contexto,
        usuario_id=cuerpo.usuario_id,
        sku=cuerpo.sku,
        motivo=cuerpo.motivo,
    )


@router.put("/exclusions/{exclusion_id}", dependencies=_conciliar)
def put_exclusion(
    exclusion_id: str, cuerpo: CambioExclusion, contexto: ContextoDep
) -> dict:
    return modificar_exclusion(
        contexto,
        usuario_id=cuerpo.usuario_id,
        exclusion_id=exclusion_id,
        motivo=cuerpo.motivo,
        activo=cuerpo.activo,
    )
