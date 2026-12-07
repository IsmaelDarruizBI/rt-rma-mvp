"""Conciliacion de inventario con un recuento fisico (DEC-AJ-59 a 68;
diseño: docs/ajuste-inventario-pdf-discovery.md).

    previsualizar_conciliacion   el plan completo; no escribe nada
    preparar_recuento            permiso, lectura del PDF, fecha efectiva y
                                 archivo original guardado (antes de la
                                 transaccion)
    aplicar_conciliacion         la conciliacion completa, atomica y
                                 revalidada (etapa 3)
    previsualizar_carga_inicial  el plan de CONC-0000
    registrar_carga_inicial      CONC-0000 sin crear ni modificar
                                 movimientos (etapa 3; herramienta)
    listar_conciliaciones, detalle_de_conciliacion,
    movimientos_de_conciliacion, documento_de_conciliacion   historial
    listar_exclusiones, crear_exclusion, modificar_exclusion
    limpiar_documentos_huerfanos

Transaccion de aplicar (§10.3 del diseño). Antes: permiso, PDF leido y
validado, objeto guardado en el almacenamiento (``asegurar``, idempotente).
Dentro, en este orden:

1. cerrojo exclusivo (``conciliacion_inventario_cerrojo``): ordena las
   conciliaciones entre si y con las altas de productos, las exclusiones,
   la limpieza de documentos y los ingresos de la carga inicial;
2. todos los productos bloqueados en orden: nadie mueve stock ni cambia un
   producto hasta el final;
3. el permiso de nuevo, con los roles vigentes;
4. relectura del universo, exclusiones, previas y carga inicial, y el plan
   recalculado: si la huella no es la aprobada, ``PLAN_CAMBIADO`` y nada;
5. el plan tiene que ser aplicable (ninguna excepcion general; las de un
   producto o una fila quedan registradas, sin ajuste: DEC-AJ-74);
6. el documento verificado otra vez con el cerrojo tomado (si la limpieza lo
   borro antes, se vuelve a guardar; si no coincide, no se aplica);
7. un ajuste por producto valido con diferencia, con la regla del ajuste manual
   (``registrar_movimiento_operativo``: fisico >= reservado >= 0, motivo,
   referencia y operacion unicas) y el permiso de conciliar, en lote;
8. la conciliacion, el snapshot completo y los vinculos;
9. el libro concilia con los saldos (``v_conciliacion_inventario``).

Cualquier falla revierte todo: ni ajustes, ni conciliacion, ni vinculos.
"""

import logging
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from app.core import correlacion
from app.core import medicion as mediciones
from app.domain.models.recuento import RecuentoLeido
from app.integraciones.inventario_pdf import (
    MAX_MEMORIA_LECTURA,
    RecuentoIlegibleError,
    leer_recuento_pdf,
    leer_recuento_pdf_aislado,
)
from app.integraciones.memoria import memoria_actual
from app.repositories.conciliaciones import (
    ConciliacionesRepository,
    NuevaConciliacion,
)
from app.repositories.exceptions import PersistenciaError
from app.services import (
    EntidadNoEncontradaError,
    PrecondicionInvalidaError,
    permisos,
    registrar_movimiento_operativo,
    situacion_inventario,
    tipo_de_ajuste,
    validar_alguno_de,
)
from app.services.conciliacion_inventario import (
    EstadoLinea,
    PlanConciliacion,
    RecuentoInvalidoError,
    ceros,
    diferencia_porcentual,
    planificar,
    planificar_carga_inicial,
    posibles_coincidencias,
)
from app.storage.documentos import (
    DocumentoAlteradoError,
    DocumentoInexistenteError,
    DocumentosConciliacion,
    clave_documento,
)

from .contexto import ApplicationContext
from .medicion_conciliacion import (
    YA_REGISTRADA,
    MedicionConciliacion,
)

logger = logging.getLogger(__name__)

FUENTE_PDF = "PDF_RECUENTO"
FUENTE_CARGA_INICIAL = "CARGA_INICIAL"
CODIGO_CARGA_INICIAL = "CONC-0000"
OPERACION_APLICAR = "CONCILIAR_INVENTARIO"
OPERACION_CARGA_INICIAL = "REGISTRAR_CARGA_INICIAL_INVENTARIO"
OPERACION_DESCARGA = "DESCARGAR_DOCUMENTO_CONCILIACION"
OPERACION_LIMPIEZA = "LIMPIAR_DOCUMENTOS_CONCILIACION"
# Un PDF recien subido puede no estar registrado todavia: la limpieza no
# toca los mas nuevos. Ademas, borra con el cerrojo tomado (§7.2).
ANTIGUEDAD_MINIMA_HUERFANO = timedelta(hours=24)
MAX_MOTIVO = 500


# --- Lectura del PDF ---------------------------------------------------------


def lectura_aislada() -> bool:
    """El PDF se lee en un proceso aparte, con tiempo y memoria acotados
    (``RMA_PDF_LECTURA_AISLADA``, activada por defecto; las pruebas que no
    la ejercitan la desactivan para no arrancar un proceso por caso)."""
    return os.environ.get("RMA_PDF_LECTURA_AISLADA", "1") != "0"


EVENTO_LECTURA = "lectura_pdf_recuento"


def _registrar_lectura(
    *,
    aislada: bool,
    inicio: float,
    tamano: int,
    resultado: str,
    medicion: dict,
    paginas: int | None = None,
    codigo: str | None = None,
) -> None:
    """Un registro estructurado por lectura (B2 de E5-A): tiempo, memoria
    del lector, del backend y del contenedor, paginas, correlacion y el
    codigo del rechazo. **Nunca** el contenido del PDF, sus filas, el
    mensaje del rechazo ni sus detalles (pueden citar SKU, nombres o
    cantidades). Medir nunca cambia el resultado de la lectura."""
    try:
        datos = {
            "correlacion": correlacion.actual(),
            "resultado": resultado,
            "codigo": codigo,
            "aislada": aislada,
            "duracion_ms": round((time.perf_counter() - inicio) * 1000),
            "bytes": tamano,
            "paginas": paginas,
            "lector_pico_kb": medicion.get("lector_pico_kb"),
            "lector_salida": medicion.get("lector_salida"),
            "lector_limite_kb": medicion.get("lector_limite_kb"),
            **memoria_actual(),
        }
    except Exception:  # noqa: BLE001 - una medicion fallida no es un error
        return
    mediciones.registrar(EVENTO_LECTURA, datos)


def leer_recuento(contenido: bytes) -> RecuentoLeido:
    """El recuento del PDF, o ``RecuentoInvalidoError`` con el codigo del
    lector (archivo ilegible, formato no reconocido, incompleto...).
    Cada lectura deja un registro estructurado (``_registrar_lectura``)."""
    aislada = lectura_aislada()
    medicion: dict = {}
    inicio = time.perf_counter()
    registro = {
        "aislada": aislada,
        "inicio": inicio,
        "tamano": len(contenido),
        "medicion": medicion,
    }
    try:
        if aislada:
            medicion["lector_limite_kb"] = MAX_MEMORIA_LECTURA // 1024
            recuento = leer_recuento_pdf_aislado(contenido, medicion=medicion)
        else:
            recuento = leer_recuento_pdf(contenido)
    except RecuentoIlegibleError as error:
        _registrar_lectura(
            **registro, resultado="rechazado", codigo=error.codigo.value
        )
        raise RecuentoInvalidoError(
            error.codigo.value, str(error), error.detalles
        ) from error
    except BaseException:
        _registrar_lectura(**registro, resultado="error")
        raise
    _registrar_lectura(**registro, resultado="ok", paginas=recuento.paginas)
    return recuento


# --- Resultados --------------------------------------------------------------


@dataclass(frozen=True)
class VistaPreviaConciliacion:
    archivo_nombre: str | None
    recuento: RecuentoLeido
    plan: PlanConciliacion

    def json(self) -> dict:
        r = self.recuento
        return {
            "archivo": {
                "nombre": self.archivo_nombre,
                "huella": r.huella,
                "bytes": r.bytes,
                "paginas": r.paginas,
                "formato": r.formato,
                "fuente": r.fuente,
                "generado_en": r.generado_en.isoformat()
                if r.generado_en
                else None,
                "filas": len(r.filas),
                "unidades": r.unidades,
                "sku_distintos": r.sku_distintos,
            },
            # DEC-AJ-67: aplicar exige confirmar que el PDF es el recuento
            # completo; la pantalla lo pide siempre.
            "requiere_confirmar_recuento_completo": True,
            **self.plan.json(),
        }


@dataclass(frozen=True)
class RecuentoPreparado:
    """El PDF leido, validado y guardado, listo para la transaccion."""

    usuario_id: str
    contenido: bytes
    nombre_archivo: str
    recuento: RecuentoLeido
    corte: datetime
    corte_motivo: str | None
    generado_en: datetime | None
    objeto_clave: str


@dataclass(frozen=True)
class ConciliacionAplicada:
    codigo: str
    fuente: str
    plan: PlanConciliacion
    movimientos: int
    ya_registrada: bool = False

    def json(self) -> dict:
        plan = self.plan.json()
        return {
            "codigo": self.codigo,
            "fuente": self.fuente,
            "ya_registrada": self.ya_registrada,
            "movimientos": self.movimientos,
            "huella": plan["huella"],
            "corte": plan["corte"],
            "indicadores": plan["indicadores"],
            "ausencias": plan["ausencias"],
        }


# --- Comunes -----------------------------------------------------------------


def _repositorio(contexto: ApplicationContext) -> ConciliacionesRepository:
    if contexto.conciliaciones is None:
        raise RecuentoInvalidoError(
            "CONCILIACION_NO_DISPONIBLE",
            "La conciliación de inventario necesita la persistencia "
            "PostgreSQL.",
        )
    return contexto.conciliaciones


def _documentos(contexto: ApplicationContext) -> DocumentosConciliacion:
    if contexto.fotos is None:
        raise RecuentoInvalidoError(
            "ALMACENAMIENTO_NO_CONFIGURADO",
            "Aplicar una conciliación guarda el PDF original y este entorno "
            "no tiene almacenamiento configurado.",
        )
    return DocumentosConciliacion(contexto.fotos)


def _autorizar(contexto: ApplicationContext, usuario_id: str):
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_alguno_de(usuario, permisos.INVENTARIO_CONCILIAR)
    return usuario


def _con_zona(contexto: ApplicationContext, momento: datetime) -> datetime:
    """Una fecha sin zona es hora local del negocio."""
    if momento.tzinfo is None:
        return momento.replace(tzinfo=contexto.zona_horaria)
    return momento


def _texto(valor: str | None, maximo: int = MAX_MOTIVO) -> str | None:
    limpio = (valor or "").strip() or None
    if limpio is not None and len(limpio) > maximo:
        raise PrecondicionInvalidaError(
            f"El texto supera los {maximo} caracteres."
        )
    return limpio


def _fechas(
    contexto: ApplicationContext,
    recuento: RecuentoLeido,
    corte: datetime | None,
) -> tuple[datetime, datetime | None]:
    """DEC-AJ-68: la fecha efectiva es la del PDF salvo que se indique
    otra (con motivo, lo controla el plan). Sin fecha en el PDF, es
    obligatoria."""
    generado = (
        _con_zona(contexto, recuento.generado_en)
        if recuento.generado_en
        else None
    )
    efectivo = _con_zona(contexto, corte) if corte else generado
    if efectivo is None:
        raise RecuentoInvalidoError(
            "SIN_FECHA_DE_GENERACION",
            "El PDF no dice cuándo se generó: indicá la fecha efectiva del "
            "recuento y su motivo.",
        )
    return efectivo, generado


def _leer_estado(repositorio: ConciliacionesRepository, corte: datetime):
    return (
        repositorio.productos_al_corte(corte),
        repositorio.exclusiones_vigentes(),
        repositorio.conciliaciones_previas(),
    )


def _coexistencias(repositorio, recuento, productos, exclusiones):
    """La evidencia del historial sobre los ausentes (DEC-AJ-74). Se lee en
    el mismo instante que el resto del estado."""
    return repositorio.coexistencias(
        *posibles_coincidencias(recuento, productos, exclusiones)
    )


# --- Vista previa ------------------------------------------------------------


def previsualizar_conciliacion(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    contenido: bytes,
    nombre_archivo: str | None = None,
    corte: datetime | None = None,
    corte_motivo: str | None = None,
) -> VistaPreviaConciliacion:
    """El plan completo de la conciliacion, sin escribir nada.

    ``corte``: la fecha efectiva del recuento; sin ella, la de generacion
    del PDF. Si difiere de la del PDF, o si el PDF no la tiene, el motivo es
    obligatorio (el plan lo informa como excepcion)."""
    _autorizar(contexto, usuario_id)
    repositorio = _repositorio(contexto)
    recuento = leer_recuento(contenido)
    efectivo, generado = _fechas(contexto, recuento, corte)
    with contexto.lectura():
        productos, exclusiones, previas = _leer_estado(repositorio, efectivo)
        iniciales = repositorio.ingresos_iniciales_sin_conciliacion()
        coexistencias = _coexistencias(
            repositorio, recuento, productos, exclusiones
        )
    plan = planificar(
        recuento,
        corte=efectivo,
        corte_motivo=_texto(corte_motivo),
        generado_en=generado,
        productos=productos,
        exclusiones=exclusiones,
        previas=previas,
        carga_inicial_sin_registrar=iniciales,
        ahora=contexto.ahora(),
        coexistencias=coexistencias,
    )
    return VistaPreviaConciliacion(nombre_archivo, recuento, plan)


# --- Aplicar -----------------------------------------------------------------


def preparar_recuento(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    contenido: bytes,
    nombre_archivo: str | None,
    corte: datetime | None,
    corte_motivo: str | None,
    medicion: MedicionConciliacion | None = None,
) -> RecuentoPreparado:
    """Todo lo que va antes de la transaccion: el permiso (antes de leer el
    archivo), el PDF validado, la fecha efectiva y el original guardado en
    el almacenamiento privado (§7.2: primero el archivo, despues la base).
    Si no se puede guardar, 503 y no se aplica nada. ``medicion`` (B7)
    recibe los tiempos de la lectura y del almacenamiento."""
    medicion = medicion or MedicionConciliacion(OPERACION_APLICAR)
    _autorizar(contexto, usuario_id)
    _repositorio(contexto)
    documentos = _documentos(contexto)
    with medicion.tramo("lectura_pdf"):
        recuento = leer_recuento(contenido)
    efectivo, generado = _fechas(contexto, recuento, corte)
    with medicion.tramo("almacenamiento"):
        objeto = _guardar_documento(documentos, contenido, recuento.huella)
    return RecuentoPreparado(
        usuario_id=usuario_id,
        contenido=contenido,
        nombre_archivo=_texto(nombre_archivo, 255) or "recuento.pdf",
        recuento=recuento,
        corte=efectivo,
        corte_motivo=_texto(corte_motivo),
        generado_en=generado,
        objeto_clave=objeto,
    )


def _revalidar_en_transaccion(
    contexto: ApplicationContext,
    preparado: RecuentoPreparado,
    repositorio: ConciliacionesRepository,
    medicion: MedicionConciliacion,
):
    """Pasos 1 a 3: cerrojo, productos bloqueados y permiso vigente. La
    medicion separa la espera de cada bloqueo (B7)."""
    medicion.marcar("espera_bloqueos_inicio")
    repositorio.tomar_cerrojo()
    medicion.marcar("cerrojo_tomado")
    repositorio.bloquear_universo()
    medicion.marcar("productos_bloqueados")
    return _autorizar(contexto, preparado.usuario_id)


def _en_curso(contexto: ApplicationContext) -> bool:
    unidad = getattr(contexto, "unidad_de_trabajo", None)
    try:
        return bool(unidad is not None and unidad.en_curso())
    except Exception:  # noqa: BLE001
        return False


@contextmanager
def _medida(
    contexto: ApplicationContext,
    medicion: MedicionConciliacion | None,
    operacion: str,
) -> Iterator[MedicionConciliacion]:
    """La medicion de B7. Si la trae quien llama (la API, que conoce la
    transaccion de la clave de idempotencia), la emite el despues de la
    confirmacion. Si no, el caso de uso la emite al terminar, y la marca
    confirmada solo si la transaccion era suya."""
    if medicion is not None:
        yield medicion
        return
    medicion = MedicionConciliacion(operacion)
    confirma_aqui = not _en_curso(contexto)
    try:
        yield medicion
    except BaseException as error:
        medicion.emitir(error=error)
        raise
    if confirma_aqui:
        medicion.marcar("confirmada")
    medicion.emitir()


def _exigir_plan(plan: PlanConciliacion, huella_plan: str) -> None:
    if plan.conciliacion_aplicada is not None:
        raise RecuentoInvalidoError(
            "ARCHIVO_YA_APLICADO",
            f"Este archivo ya se aplicó en {plan.conciliacion_aplicada}: no "
            "se aplicó nada.",
            [plan.conciliacion_aplicada],
        )
    if plan.huella != huella_plan:
        raise RecuentoInvalidoError(
            "PLAN_CAMBIADO",
            "El inventario cambió desde la vista previa (movimientos, "
            "productos, exclusiones o conciliaciones): no se aplicó nada. "
            "Repetí la vista previa.",
        )
    if not plan.aplicable:
        codigos = sorted({e.codigo for e in plan.excepciones if e.bloqueante})
        raise RecuentoInvalidoError(
            "PLAN_NO_APLICABLE",
            "El plan tiene excepciones bloqueantes: no se aplicó nada.",
            codigos,
        )


def _guardar_documento(
    documentos: DocumentosConciliacion, contenido: bytes, huella: str
) -> str:
    """El original guardado y verificado. Un objeto con esa clave y otra
    huella es un error de integridad: no se aplica nada y se registra."""
    try:
        clave = documentos.asegurar(contenido)
    except DocumentoAlteradoError as error:
        logger.error("Documento de conciliacion alterado: %s", error.clave)
        raise RecuentoInvalidoError(
            "DOCUMENTO_ALTERADO",
            "El PDF guardado no coincide con su huella: no se aplicó nada.",
        ) from error
    if clave != clave_documento(huella):
        raise PersistenciaError("La clave del documento no es la esperada.")
    return clave


def _asegurar_documento(
    documentos: DocumentosConciliacion, preparado: RecuentoPreparado
) -> str:
    """Paso 6: con el cerrojo tomado la limpieza no puede borrar el objeto
    hasta que la transaccion termine."""
    return _guardar_documento(
        documentos, preparado.contenido, preparado.recuento.huella
    )


def _motivo_ajuste(contexto, codigo: str, corte: datetime) -> str:
    local = corte.astimezone(contexto.zona_horaria)
    return (
        f"Conciliación de inventario {codigo}, recuento al "
        f"{local:%d/%m/%Y %H:%M:%S}"
    )


def _ajustes(contexto, plan: PlanConciliacion, codigo: str, usuario, fecha):
    """Paso 7: los movimientos con la regla del ajuste de stock
    (``registrar_movimiento_operativo``), leidos una sola vez. Solo de las
    lineas con ajuste: una en excepcion nunca genera un movimiento."""
    lineas = [
        linea
        for linea in plan.lineas
        if linea.estado
        in (EstadoLinea.AJUSTE_POSITIVO, EstadoLinea.AJUSTE_NEGATIVO)
    ]
    if not lineas:
        return [], {}
    ids = [linea.producto_id for linea in lineas]
    insumos = {i.id: i for i in contexto.catalogos.listar_insumos()}
    ordenes = contexto.ordenes.listar_con_reservas(ids)
    situaciones = {
        s.insumo.id: s
        for s in situacion_inventario([insumos[i] for i in ids], ordenes)
    }
    # QA etapa 3, F11: la regla busca repetidos por operacion o por
    # referencia; solo pueden serlo los de esta conciliacion.
    existentes = [
        m
        for m in contexto.catalogos.listar_movimientos_stock()
        if (m.referencia or "").upper() == codigo
        or (m.operacion_id or "").startswith(codigo + ":")
    ]
    motivo = _motivo_ajuste(contexto, codigo, plan.corte)
    movimientos, por_linea = [], {}
    for linea in lineas:
        situacion = situaciones[linea.producto_id]
        if (
            situacion.insumo.stock_fisico != linea.fisico_antes
            or situacion.reservado != linea.reservado
        ):
            raise RecuentoInvalidoError(
                "PLAN_CAMBIADO",
                f"El stock de {linea.producto_id} no coincide con el del "
                "plan: no se aplicó nada. Repetí la vista previa.",
            )
        movimiento = registrar_movimiento_operativo(
            situacion,
            tipo=tipo_de_ajuste(linea.diferencia),
            cantidad=abs(linea.diferencia),
            usuario=usuario,
            fecha=fecha,
            motivo=motivo,
            existentes=existentes,
            referencia=codigo,
            operacion_id=f"{codigo}:{linea.producto_id}",
            confirmado=True,
            roles=permisos.INVENTARIO_CONCILIAR,
        )
        if movimiento.stock_resultante != linea.fisico_despues:
            raise PersistenciaError(
                f"El ajuste de {linea.producto_id} deja "
                f"{movimiento.stock_resultante} y el plan dice "
                f"{linea.fisico_despues}."
            )
        movimientos.append(movimiento)
        por_linea[linea.numero] = [movimiento.id]
    return movimientos, por_linea


def _nueva(
    preparado: RecuentoPreparado,
    plan: PlanConciliacion,
    *,
    codigo: str,
    fuente: str,
    operacion: str,
    fecha: datetime,
    movimientos: dict[int, list[str]],
) -> NuevaConciliacion:
    r = preparado.recuento
    return NuevaConciliacion(
        codigo=codigo,
        fuente=fuente,
        archivo_nombre=preparado.nombre_archivo,
        archivo_sha256=r.huella,
        objeto_clave=preparado.objeto_clave,
        archivo_bytes=r.bytes,
        archivo_paginas=r.paginas,
        generado_en=preparado.generado_en,
        corte=preparado.corte,
        corte_motivo=preparado.corte_motivo,
        filas_archivo=len(r.filas),
        unidades_archivo=Decimal(r.unidades),
        indicadores=plan.json()["indicadores"] | {
            "ausencias": plan.json()["ausencias"]
        },
        huella_plan=plan.huella,
        usuario_id=preparado.usuario_id,
        operacion=operacion,
        aplicada_en=fecha,
        lineas=plan.lineas,
        movimientos=movimientos,
    )


def _exigir_libro_conciliado(repositorio: ConciliacionesRepository) -> None:
    """Paso 9 (I-4)."""
    descuadrados = repositorio.saldos_descuadrados()
    if descuadrados:
        raise PersistenciaError(
            "El libro no concilia con los saldos de "
            + ", ".join(descuadrados[:10])
            + ": no se aplicó nada."
        )


def aplicar_conciliacion(
    contexto: ApplicationContext,
    preparado: RecuentoPreparado,
    *,
    huella_plan: str,
    recuento_completo_confirmado: bool,
    medicion: MedicionConciliacion | None = None,
) -> ConciliacionAplicada:
    """La conciliacion completa, atomica y revalidada (ver el modulo).
    Se une a la transaccion en curso (la de la clave de idempotencia).
    ``medicion``: B7 (``_medida``); no cambia nada de lo anterior."""
    with _medida(contexto, medicion, OPERACION_APLICAR) as medida:
        medida.marcar("confirmacion")
        if not recuento_completo_confirmado:
            raise RecuentoInvalidoError(
                "CONFIRMACION_REQUERIDA",
                "Confirmá que el PDF es el recuento completo del inventario, "
                "sin filtros ni exclusiones parciales: no se aplicó nada.",
            )
        return _aplicar(contexto, preparado, huella_plan, medida)


def _aplicar(
    contexto: ApplicationContext,
    preparado: RecuentoPreparado,
    huella_plan: str,
    medida: MedicionConciliacion,
) -> ConciliacionAplicada:
    repositorio = _repositorio(contexto)
    documentos = _documentos(contexto)
    medida.marcar("transaccion_inicio")
    with contexto.transaccion():
        usuario = _revalidar_en_transaccion(
            contexto, preparado, repositorio, medida
        )
        with medida.tramo("lectura_estado"):
            productos, exclusiones, previas = _leer_estado(
                repositorio, preparado.corte
            )
            iniciales = repositorio.ingresos_iniciales_sin_conciliacion()
            coexistencias = _coexistencias(
                repositorio, preparado.recuento, productos, exclusiones
            )
        with medida.tramo("plan"):
            plan = planificar(
                preparado.recuento,
                corte=preparado.corte,
                corte_motivo=preparado.corte_motivo,
                generado_en=preparado.generado_en,
                productos=productos,
                exclusiones=exclusiones,
                previas=previas,
                carga_inicial_sin_registrar=iniciales,
                ahora=contexto.ahora(),
                coexistencias=coexistencias,
            )
            _exigir_plan(plan, huella_plan)
        medida.contar(productos=len(plan.lineas))
        with medida.tramo("documento"):
            _asegurar_documento(documentos, preparado)
        with medida.tramo("escritura"):
            fecha = contexto.ahora()
            codigo = repositorio.siguiente_codigo()
            movimientos, por_linea = _ajustes(
                contexto, plan, codigo, usuario, fecha
            )
            repositorio.insertar_movimientos(movimientos)
            repositorio.registrar(
                _nueva(
                    preparado,
                    plan,
                    codigo=codigo,
                    fuente=FUENTE_PDF,
                    operacion=OPERACION_APLICAR,
                    fecha=fecha,
                    movimientos=por_linea,
                )
            )
            _exigir_libro_conciliado(repositorio)
        medida.contar(conciliacion=codigo, movimientos=len(movimientos))
        medida.marcar("fin_del_bloque")
    logger.info(
        "Conciliacion %s aplicada: %s ajustes, archivo %s",
        codigo,
        len(movimientos),
        preparado.recuento.huella,
    )
    return ConciliacionAplicada(codigo, FUENTE_PDF, plan, len(movimientos))


# --- Carga inicial (CONC-0000) -----------------------------------------------


def _plan_carga_inicial(
    contexto, repositorio, recuento, corte, corte_motivo, generado
) -> PlanConciliacion:
    productos, exclusiones, previas = _leer_estado(repositorio, corte)
    return planificar_carga_inicial(
        recuento,
        corte=corte,
        corte_motivo=corte_motivo,
        generado_en=generado,
        productos=productos,
        exclusiones=exclusiones,
        previas=previas,
        ingresos=repositorio.ingresos_iniciales(),
        ahora=contexto.ahora(),
        zona=contexto.zona_horaria,
    )


def _corte_explicito(corte: datetime | None) -> datetime:
    if corte is None:
        raise RecuentoInvalidoError(
            "CORTE_REQUERIDO",
            "La carga inicial exige la fecha efectiva explícita del recuento "
            "(verificada antes de registrarla).",
        )
    return corte


def previsualizar_carga_inicial(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    contenido: bytes,
    nombre_archivo: str | None = None,
    corte: datetime | None = None,
    corte_motivo: str | None = None,
) -> VistaPreviaConciliacion:
    """El plan de CONC-0000, sin escribir nada."""
    _autorizar(contexto, usuario_id)
    repositorio = _repositorio(contexto)
    recuento = leer_recuento(contenido)
    efectivo, generado = _fechas(contexto, recuento, _corte_explicito(corte))
    with contexto.lectura():
        plan = _plan_carga_inicial(
            contexto,
            repositorio,
            recuento,
            efectivo,
            _texto(corte_motivo),
            generado,
        )
    return VistaPreviaConciliacion(nombre_archivo, recuento, plan)


def _exigir_conteos(
    repositorio: ConciliacionesRepository, esperados: dict[str, int]
) -> None:
    actuales = repositorio.conteos_inventario()
    distintas = sorted(
        t for t in actuales if esperados.get(t) != actuales[t]
    )
    if distintas or set(esperados) - set(actuales):
        raise RecuentoInvalidoError(
            "RESPALDO_DESACTUALIZADO",
            "El inventario o su configuración cambió después del respaldo "
            f"previo ({', '.join(distintas) or 'tablas distintas'}): no se "
            "registró nada. Tomar otro respaldo con su ensayo.",
        )


def registrar_carga_inicial(
    contexto: ApplicationContext,
    preparado: RecuentoPreparado,
    *,
    huella_plan: str,
    autorizacion: str,
    medicion: MedicionConciliacion | None = None,
    auditoria: dict | None = None,
    conteos_esperados: dict[str, int] | None = None,
) -> ConciliacionAplicada:
    """Registra CONC-0000: la carga inicial ya hecha (ingresos INV-INICIAL)
    pasa a ser la primera conciliacion, con el PDF del recuento como
    original, sus lineas y los ingresos vinculados. No crea, modifica ni
    elimina movimientos. Idempotente: con el mismo archivo ya registrado
    devuelve CONC-0000 sin cambios. ``autorizacion`` (la referencia de quien
    la autorizo) queda auditada. ``medicion``: B7, como al aplicar.
    ``auditoria``: lo que agrega la herramienta (entorno, destino, respaldo
    verificado), en la misma accion auditada y la misma transaccion.
    ``conteos_esperados``: los del manifiesto del respaldo previo; con el
    cerrojo y los productos bloqueados, las tablas del inventario tienen que
    tenerlos (nada cambio desde la copia), o no se registra nada."""
    with _medida(contexto, medicion, OPERACION_CARGA_INICIAL) as medida:
        return _registrar_carga_inicial(
            contexto,
            preparado,
            huella_plan,
            autorizacion,
            medida,
            auditoria,
            conteos_esperados,
        )


def _registrar_carga_inicial(
    contexto: ApplicationContext,
    preparado: RecuentoPreparado,
    huella_plan: str,
    autorizacion: str,
    medida: MedicionConciliacion,
    auditoria: dict | None = None,
    conteos_esperados: dict[str, int] | None = None,
) -> ConciliacionAplicada:
    autorizacion = _texto(autorizacion)
    if not autorizacion:
        raise PrecondicionInvalidaError(
            "Registrar la carga inicial exige la referencia de la "
            "autorización."
        )
    repositorio = _repositorio(contexto)
    documentos = _documentos(contexto)
    medida.marcar("transaccion_inicio")
    with contexto.transaccion():
        _revalidar_en_transaccion(contexto, preparado, repositorio, medida)
        if conteos_esperados is not None:
            _exigir_conteos(repositorio, conteos_esperados)
        with medida.tramo("plan"):
            plan = _plan_carga_inicial(
                contexto,
                repositorio,
                preparado.recuento,
                preparado.corte,
                preparado.corte_motivo,
                preparado.generado_en,
            )
        medida.contar(productos=len(plan.lineas), movimientos=0)
        if plan.conciliacion_aplicada == CODIGO_CARGA_INICIAL:
            medida.resultado = YA_REGISTRADA
            medida.contar(conciliacion=CODIGO_CARGA_INICIAL)
            return ConciliacionAplicada(
                CODIGO_CARGA_INICIAL,
                FUENTE_CARGA_INICIAL,
                plan,
                0,
                ya_registrada=True,
            )
        _exigir_plan(plan, huella_plan)
        with medida.tramo("documento"):
            _asegurar_documento(documentos, preparado)
        medida.marcar("escritura")
        fecha = contexto.ahora()
        vinculos = {
            linea.numero: list(linea.movimientos_vinculados)
            for linea in plan.lineas
            if linea.movimientos_vinculados
        }
        repositorio.registrar(
            _nueva(
                preparado,
                plan,
                codigo=CODIGO_CARGA_INICIAL,
                fuente=FUENTE_CARGA_INICIAL,
                operacion=OPERACION_CARGA_INICIAL,
                fecha=fecha,
                movimientos=vinculos,
            )
        )
        pendientes = repositorio.ingresos_iniciales_sin_conciliacion()
        if pendientes:
            raise PersistenciaError(
                f"Quedaron {pendientes} ingresos de la carga inicial sin "
                "vincular: no se registró nada."
            )
        _exigir_libro_conciliado(repositorio)
        repositorio.auditar(
            usuario_id=preparado.usuario_id,
            operacion="AUTORIZAR_CARGA_INICIAL_INVENTARIO",
            respuesta={
                "conciliacion": CODIGO_CARGA_INICIAL,
                "autorizacion": autorizacion,
                "archivo_sha256": preparado.recuento.huella,
                "corte": preparado.corte.isoformat(),
                "huella_plan": plan.huella,
                "ingresos_vinculados": sum(len(v) for v in vinculos.values()),
                **({"ejecucion": dict(auditoria)} if auditoria else {}),
            },
        )
        medida.contar(conciliacion=CODIGO_CARGA_INICIAL)
        medida.marcar("fin_del_bloque")
    vinculados = sum(len(v) for v in vinculos.values())
    logger.info(
        "Carga inicial registrada como %s: %s ingresos vinculados",
        CODIGO_CARGA_INICIAL,
        vinculados,
    )
    return ConciliacionAplicada(
        CODIGO_CARGA_INICIAL, FUENTE_CARGA_INICIAL, plan, vinculados
    )


# --- Historial ---------------------------------------------------------------


def _json(valor):
    datos = asdict(valor)
    return {
        k: (
            format(v.normalize(), "f")
            if isinstance(v, Decimal) and v == v.to_integral()
            else str(v)
            if isinstance(v, Decimal)
            else v.isoformat()
            if isinstance(v, datetime)
            else list(v)
            if isinstance(v, tuple)
            else v
        )
        for k, v in datos.items()
    }


def listar_conciliaciones(
    contexto: ApplicationContext, *, usuario_id: str
) -> list[dict]:
    _autorizar(contexto, usuario_id)
    repositorio = _repositorio(contexto)
    with contexto.lectura():
        return [_json(r) for r in repositorio.listar()]


def _existente(repositorio, codigo: str):
    resumen = repositorio.obtener(codigo)
    if resumen is None:
        raise EntidadNoEncontradaError(f"No existe la conciliación {codigo}.")
    return resumen


def detalle_de_conciliacion(
    contexto: ApplicationContext, *, usuario_id: str, codigo: str
) -> dict:
    """La conciliacion y su snapshot completo, tal como se aplico: no
    depende del estado actual del catalogo."""
    _autorizar(contexto, usuario_id)
    repositorio = _repositorio(contexto)
    with contexto.lectura():
        resumen = _existente(repositorio, codigo)
        lineas = repositorio.lineas(codigo)
    return {
        **_json(resumen),
        "detalle": [_linea_historica(linea) for linea in lineas],
    }


def _linea_historica(linea) -> dict:
    """La linea persistida y lo que se deriva de ella con las mismas
    funciones del plan (sin datos actuales del catalogo)."""
    por_ausencia, explicito = ceros(
        linea.presente_en_archivo,
        linea.contada,
        linea.producto_id is not None and linea.contada is not None,
    )
    porcentaje = diferencia_porcentual(
        linea.diferencia, linea.teorico_al_corte
    )
    return {
        **_json(linea),
        "cero_por_ausencia": por_ausencia,
        "cero_explicito": explicito,
        "diferencia_porcentual": (
            None
            if porcentaje is None
            else format(porcentaje.normalize(), "f")
        ),
    }


def movimientos_de_conciliacion(
    contexto: ApplicationContext, *, usuario_id: str, codigo: str
) -> list[dict]:
    _autorizar(contexto, usuario_id)
    repositorio = _repositorio(contexto)
    with contexto.lectura():
        _existente(repositorio, codigo)
        return [_json(m) for m in repositorio.movimientos(codigo)]


def documento_de_conciliacion(
    contexto: ApplicationContext, *, usuario_id: str, codigo: str
) -> tuple[bytes, str]:
    """El PDF original, solo si su SHA-256 es el registrado. La descarga y
    un fallo de integridad quedan auditados."""
    _autorizar(contexto, usuario_id)
    repositorio = _repositorio(contexto)
    documentos = _documentos(contexto)
    with contexto.lectura():
        documento = repositorio.documento(codigo)
    if documento is None:
        raise EntidadNoEncontradaError(f"No existe la conciliación {codigo}.")
    respuesta = {"conciliacion": codigo, "sha256": documento.archivo_sha256}
    try:
        datos = documentos.obtener_verificado(
            documento.objeto_clave, documento.archivo_sha256
        )
    except DocumentoAlteradoError as error:
        logger.error(
            "Integridad: el documento de %s no coincide con su huella", codigo
        )
        with contexto.transaccion():
            repositorio.auditar(
                usuario_id=usuario_id,
                operacion=OPERACION_DESCARGA,
                respuesta={**respuesta, "encontrado": error.encontrada},
                rechazo="El documento no coincide con su huella registrada.",
            )
        raise RecuentoInvalidoError(
            "DOCUMENTO_ALTERADO",
            "El PDF guardado no coincide con su huella registrada: no se "
            "entrega. Avisá a Administración.",
        ) from error
    except DocumentoInexistenteError:
        # QA etapa 3, F9: el original de una conciliacion aplicada no esta.
        logger.error("Integridad: falta el documento de %s", codigo)
        with contexto.transaccion():
            repositorio.auditar(
                usuario_id=usuario_id,
                operacion=OPERACION_DESCARGA,
                respuesta=respuesta,
                rechazo="El documento original no está en el almacenamiento.",
            )
        raise
    with contexto.transaccion():
        repositorio.auditar(
            usuario_id=usuario_id,
            operacion=OPERACION_DESCARGA,
            respuesta=respuesta,
        )
    return datos, documento.archivo_nombre


# --- Exclusiones -------------------------------------------------------------


def listar_exclusiones(
    contexto: ApplicationContext, *, usuario_id: str
) -> list[dict]:
    _autorizar(contexto, usuario_id)
    repositorio = _repositorio(contexto)
    with contexto.lectura():
        return [_json(e) for e in repositorio.listar_exclusiones()]


def crear_exclusion(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    sku: str,
    motivo: str,
) -> dict:
    """Un SKU de servicio que las conciliaciones ignoran (§5.2). No puede
    ser el SKU de un producto. Auditado en ``cambio_configuracion``."""
    _autorizar(contexto, usuario_id)
    repositorio = _repositorio(contexto)
    sku = _texto(sku, 120)
    motivo = _texto(motivo)
    if not sku or not motivo:
        raise PrecondicionInvalidaError(
            "La exclusión exige el SKU y el motivo."
        )
    with contexto.transaccion():
        # Con el cerrojo: no se cruza con una conciliacion en curso.
        repositorio.tomar_cerrojo()
        productos = repositorio.productos_con_sku(sku)
        if productos:
            raise RecuentoInvalidoError(
                "EXCLUSION_CON_PRODUCTO",
                f"El SKU {sku} es el código de {', '.join(productos)}: un "
                "producto no se excluye.",
            )
        if any(
            e.sku.lower() == sku.lower()
            for e in repositorio.listar_exclusiones()
        ):
            raise RecuentoInvalidoError(
                "EXCLUSION_EXISTENTE",
                f"El SKU {sku} ya tiene una exclusión: modificala.",
            )
        nueva = repositorio.crear_exclusion(
            sku=sku,
            motivo=motivo,
            usuario_id=usuario_id,
            fecha=contexto.ahora(),
        )
        creada = repositorio.obtener_exclusion(nueva)
    return _json(creada)


def modificar_exclusion(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    exclusion_id: str,
    motivo: str | None = None,
    activo: bool | None = None,
) -> dict:
    """Cambia el motivo o la activa o desactiva. No se borra."""
    _autorizar(contexto, usuario_id)
    repositorio = _repositorio(contexto)
    with contexto.transaccion():
        repositorio.tomar_cerrojo()
        actual = repositorio.obtener_exclusion(exclusion_id)
        if actual is None:
            raise EntidadNoEncontradaError(
                f"No existe la exclusión {exclusion_id}."
            )
        nuevo_motivo = _texto(motivo) or actual.motivo
        nuevo_activo = actual.activo if activo is None else activo
        if nuevo_activo and not actual.activo:
            productos = repositorio.productos_con_sku(actual.sku)
            if productos:
                raise RecuentoInvalidoError(
                    "EXCLUSION_CON_PRODUCTO",
                    f"El SKU {actual.sku} es el código de "
                    f"{', '.join(productos)}: no se reactiva.",
                )
        if (nuevo_motivo, nuevo_activo) != (actual.motivo, actual.activo):
            repositorio.modificar_exclusion(
                actual,
                motivo=nuevo_motivo,
                activo=nuevo_activo,
                usuario_id=usuario_id,
                fecha=contexto.ahora(),
            )
        modificada = repositorio.obtener_exclusion(actual.id)
    return _json(modificada)


# --- Limpieza de documentos huerfanos ----------------------------------------


@dataclass(frozen=True)
class LimpiezaDocumentos:
    aplicada: bool
    revisados: int
    referenciados: int
    huerfanos: tuple[str, ...]
    eliminados: tuple[str, ...]
    recientes_conservados: tuple[str, ...]


def limpiar_documentos_huerfanos(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    aplicar: bool = False,
) -> LimpiezaDocumentos:
    """PDF del prefijo ``conciliaciones/`` que ninguna conciliacion usa
    (una aplicacion que fallo despues de guardar el original).

    Nunca borra el documento de una conciliacion aplicada ni el de una en
    curso (ABI-60): primero lista el almacenamiento, deja de lado los mas
    nuevos que ``ANTIGUEDAD_MINIMA_HUERFANO`` y, para borrar cada uno, toma
    el cerrojo de la conciliacion, vuelve a comprobar en la base que nadie
    lo usa y lo borra con el cerrojo tomado. Una aplicacion que reutiliza
    ese objeto lo verifica (y si falta, lo vuelve a guardar) con el mismo
    cerrojo: o la limpieza borra antes y la aplicacion lo repone, o la
    aplicacion confirma antes y la limpieza lo ve referenciado. Sin
    ``aplicar`` solo informa."""
    _autorizar(contexto, usuario_id)
    repositorio = _repositorio(contexto)
    documentos = _documentos(contexto)
    ahora = contexto.ahora()
    objetos = documentos.listar()
    with contexto.lectura():
        usados = repositorio.claves_de_documentos()
    huerfanos = [o for o in objetos if o.clave not in usados]
    viejos = [
        o
        for o in huerfanos
        if ahora - o.actualizado >= ANTIGUEDAD_MINIMA_HUERFANO
    ]
    recientes = [o for o in huerfanos if o not in viejos]
    eliminados: list[str] = []
    if aplicar:
        with contexto.lectura():
            respaldo = repositorio.respaldo_de_reinicio_presente()
        if respaldo:
            # QA etapa 3, F10: un respaldo del reinicio del UAT puede
            # restaurar conciliaciones cuyos PDF parecen huerfanos.
            raise RecuentoInvalidoError(
                "RESPALDO_DE_REINICIO_PRESENTE",
                "Existe el respaldo del reinicio (rma_respaldo_reinicio): sus "
                "conciliaciones pueden restaurarse y sus PDF parecen "
                "huérfanos. No se borró nada.",
            )
        try:
            for objeto in viejos:
                with contexto.transaccion():
                    repositorio.tomar_cerrojo()
                    if objeto.clave in repositorio.claves_de_documentos():
                        continue
                    documentos.eliminar(objeto.clave)
                eliminados.append(objeto.clave)
        finally:
            # QA etapa 3, F7: lo borrado queda auditado aunque una falla
            # corte la limpieza a mitad de camino.
            with contexto.transaccion():
                repositorio.auditar(
                    usuario_id=usuario_id,
                    operacion=OPERACION_LIMPIEZA,
                    respuesta={
                        "revisados": len(objetos),
                        "eliminados": eliminados,
                        "completa": len(eliminados) == len(viejos),
                    },
                )
    return LimpiezaDocumentos(
        aplicada=aplicar,
        revisados=len(objetos),
        referenciados=len(objetos) - len(huerfanos),
        huerfanos=tuple(o.clave for o in viejos),
        eliminados=tuple(eliminados),
        recientes_conservados=tuple(o.clave for o in recientes),
    )


__all__ = [
    "ANTIGUEDAD_MINIMA_HUERFANO",
    "CODIGO_CARGA_INICIAL",
    "ConciliacionAplicada",
    "LimpiezaDocumentos",
    "RecuentoPreparado",
    "VistaPreviaConciliacion",
    "aplicar_conciliacion",
    "crear_exclusion",
    "detalle_de_conciliacion",
    "documento_de_conciliacion",
    "leer_recuento",
    "limpiar_documentos_huerfanos",
    "listar_conciliaciones",
    "listar_exclusiones",
    "modificar_exclusion",
    "movimientos_de_conciliacion",
    "preparar_recuento",
    "previsualizar_carga_inicial",
    "previsualizar_conciliacion",
    "registrar_carga_inicial",
]
