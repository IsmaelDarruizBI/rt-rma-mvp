"""Equivalencias de los productos comerciales con el catalogo maestro de
modelos (DEC-AJ-36 y 37).

- ``proponer_equivalencias``: por cada producto de las copias (catalogo de
  Ventas y Productos RT, por ``tp_id``) resuelve su modelo tecnico con la
  regla unica de ``services.equivalencia_modelos``. Caso A, un unico
  equivalente activo: APROBADA automatica. Caso B, varias
  interpretaciones: AMBIGUA. Caso C, ninguno: PENDIENTE; el modelo no se
  crea. Idempotente: sin cambios no escribe; una decision MANUAL nunca se
  pisa. La corren las sincronizaciones y Administracion.
- ``decidir_equivalencia``: Administracion aprueba (o corrige) con un
  modelo, o descarta, con auditoria. Cada decision es una version nueva.
- ``modelo_de_producto``: el modelo tecnico aprobado de un ``tp_id`` (lo
  usa la Orden de Equipos RT).

Solo lee las copias de Gestion RT: nunca escribe en ellas ni en el origen.
"""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from uuid import uuid4

from app.core.config import get_settings
from app.domain.models import (
    CambioConfiguracion,
    EntidadConfiguracion,
    EquivalenciaModelo,
    EstadoEquivalencia,
    FuenteEquivalencia,
    MetodoResolucion,
    ModeloEquipo,
    OrigenProducto,
    Usuario,
)
from app.repositories.equivalencias_modelo import (
    EquivalenciasModeloRepository,
)
from app.services import permisos
from app.services.autorizacion import validar_alguno_de
from app.services.equivalencia_modelos import misma_marca, resolver
from app.services.exceptions import (
    EntidadNoEncontradaError,
    PrecondicionInvalidaError,
)

from .configuracion import listar_modelos_administrables
from .contexto import ApplicationContext

logger = logging.getLogger(__name__)
FUENTE = FuenteEquivalencia.VENTAS_TIPO_PRODUCTO
CAMPO_MODELO = "modelo"
CAMPO_ESTADO = "estado"


def _repositorio(
    contexto: ApplicationContext,
) -> EquivalenciasModeloRepository:
    if contexto.equivalencias_modelo is None:
        raise PrecondicionInvalidaError(
            "Las equivalencias de modelos funcionan sobre la base "
            "PostgreSQL: en el modo JSON no hay copias de Gestión RT."
        )
    return contexto.equivalencias_modelo


def marca_de_origen(origen: OrigenProducto) -> str | None:
    """La marca del origen o, si la copia no la tiene (Productos RT), la de
    su categoria (``RMA_CATALOGO_MARCAS``, como el catalogo de Ventas)."""
    if (origen.marca or "").strip():
        return origen.marca
    marcas = {
        clave.strip().casefold(): nombre
        for clave, nombre in get_settings().catalogo_marcas.items()
    }
    return marcas.get((origen.categoria or "").strip().casefold())


def clave_auditoria(fuente: FuenteEquivalencia, clave: str) -> str:
    return f"{fuente.value}/{clave}"


def _cambios(
    anterior: EquivalenciaModelo | None,
    nueva: EquivalenciaModelo,
    usuario: Usuario,
) -> list[CambioConfiguracion]:
    clave = clave_auditoria(nueva.fuente, nueva.clave_origen)
    cambios = []
    for campo, antes, despues in (
        (
            CAMPO_ESTADO,
            anterior.estado.value if anterior else None,
            nueva.estado.value,
        ),
        (
            CAMPO_MODELO,
            anterior.modelo_equipo_id if anterior else None,
            nueva.modelo_equipo_id,
        ),
    ):
        if antes != despues:
            cambios.append(
                CambioConfiguracion(
                    entidad=EntidadConfiguracion.EQUIVALENCIA_MODELO,
                    clave=clave,
                    campo=campo,
                    valor_anterior=antes,
                    valor_nuevo=despues,
                    usuario_id=usuario.id,
                    fecha=nueva.registrada_en,
                )
            )
    return cambios


@dataclass
class ResumenPropuesta:
    productos: int = 0
    nuevas: int = 0
    actualizadas: int = 0
    sin_cambios: int = 0
    manuales_conservadas: int = 0
    aprobadas: int = 0
    ambiguas: int = 0
    pendientes: int = 0

    def json(self) -> dict:
        return dict(self.__dict__)


def _igual(actual: EquivalenciaModelo, nueva: EquivalenciaModelo) -> bool:
    campos = (
        "estado",
        "modelo_equipo_id",
        "candidatos",
        "denominacion_original",
        "marca_origen",
        "modelo_origen",
        "variante_origen",
        "valores_origen",
    )
    return all(getattr(actual, c) == getattr(nueva, c) for c in campos)


def propuestas(
    origenes: Iterable[OrigenProducto],
    modelos: list[ModeloEquipo],
    vigentes: dict[str, EquivalenciaModelo],
    *,
    usuario: Usuario,
    fecha,
) -> tuple[list[EquivalenciaModelo], list[str], ResumenPropuesta]:
    """Las versiones nuevas, las que reemplazan y el resumen (sin E/S)."""
    resumen = ResumenPropuesta()
    nuevas: list[EquivalenciaModelo] = []
    reemplazadas: list[str] = []
    for origen in origenes:
        resumen.productos += 1
        marca = marca_de_origen(origen)
        resolucion = resolver(marca, origen.modelo, origen.variante, modelos)
        actual = vigentes.get(origen.clave_origen)
        estado = resolucion.estado
        if actual is not None and actual.metodo is MetodoResolucion.MANUAL:
            resumen.manuales_conservadas += 1
            continue
        nueva = EquivalenciaModelo(
            id=str(uuid4()),
            fuente=origen.fuente,
            clave_origen=origen.clave_origen,
            denominacion_original=origen.denominacion_original,
            marca_origen=marca,
            modelo_origen=origen.modelo,
            variante_origen=origen.variante,
            valores_origen=origen.valores_origen,
            modelo_equipo_id=resolucion.modelo_equipo_id,
            estado=estado,
            metodo=MetodoResolucion.AUTOMATICO,
            motivo=resolucion.motivo,
            candidatos=resolucion.candidatos,
            reemplaza_a=actual.id if actual else None,
            usuario_id=usuario.id,
            registrada_en=fecha,
        )
        if actual is not None and _igual(actual, nueva):
            resumen.sin_cambios += 1
            continue
        nuevas.append(nueva)
        if actual is not None:
            reemplazadas.append(actual.id)
            resumen.actualizadas += 1
        else:
            resumen.nuevas += 1
        if estado is EstadoEquivalencia.APROBADA:
            resumen.aprobadas += 1
        elif estado is EstadoEquivalencia.AMBIGUA:
            resumen.ambiguas += 1
        else:
            resumen.pendientes += 1
    return nuevas, reemplazadas, resumen


def proponer_equivalencias(
    contexto: ApplicationContext, *, usuario_id: str
) -> ResumenPropuesta:
    """Propone o actualiza las equivalencias automaticas (ver el modulo),
    todo en una transaccion."""
    repositorio = _repositorio(contexto)
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    with contexto.transaccion():
        modelos = listar_modelos_administrables(contexto)
        vigentes = {
            e.clave_origen: e
            for e in repositorio.listar()
            if e.fuente is FUENTE
        }
        nuevas, reemplazadas, resumen = propuestas(
            repositorio.origenes(),
            modelos,
            vigentes,
            usuario=usuario,
            fecha=fecha,
        )
        if nuevas:
            repositorio.guardar(nuevas, reemplazadas)
            cambios = [
                cambio
                for nueva in nuevas
                for cambio in _cambios(
                    vigentes.get(nueva.clave_origen), nueva, usuario
                )
            ]
            if cambios and contexto.configuracion is not None:
                contexto.configuracion.registrar_cambios(cambios)
    return resumen


def proponer_tras_sincronizar(
    contexto: ApplicationContext, usuario_id: str
) -> ResumenPropuesta | None:
    """Despues de una sincronizacion exitosa. Un fallo no deshace la
    sincronizacion (ya confirmada): se registra y se puede volver a
    proponer desde Configuracion."""
    if contexto.equivalencias_modelo is None:
        return None
    try:
        return proponer_equivalencias(contexto, usuario_id=usuario_id)
    except Exception:  # noqa: BLE001 - la copia ya quedo actualizada
        logger.exception("No se pudieron proponer las equivalencias.")
        return None


class AccionEquivalencia:
    APROBAR = "APROBAR"
    DESCARTAR = "DESCARTAR"


def decidir_equivalencia(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    clave_origen: str,
    accion: str,
    modelo_equipo_id: str | None = None,
    motivo: str | None = None,
    sistema: FuenteEquivalencia = FUENTE,
) -> EquivalenciaModelo:
    """Administracion aprueba con un modelo (o corrige el aprobado) o
    descarta. Exige editar modelos de equipo. El modelo tiene que existir,
    estar activo y ser de la marca del origen. Corregir una aprobada o
    descartar exige motivo. Las Ordenes ya creadas no cambian."""
    repositorio = _repositorio(contexto)
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_alguno_de(usuario, permisos.MODELOS_EQUIPO.editar)
    motivo = (motivo or "").strip() or None
    with contexto.transaccion():
        actual = repositorio.vigente(sistema, clave_origen)
        if actual is None:
            raise EntidadNoEncontradaError(
                f"No hay una equivalencia para {clave_origen}."
            )
        if accion == AccionEquivalencia.APROBAR:
            modelo = next(
                (
                    m
                    for m in listar_modelos_administrables(contexto)
                    if m.id == (modelo_equipo_id or "").strip()
                ),
                None,
            )
            if modelo is None:
                raise EntidadNoEncontradaError(
                    f"No existe el modelo de equipo {modelo_equipo_id}."
                )
            if not modelo.activo:
                raise PrecondicionInvalidaError(
                    f"El modelo {modelo.id} no está activo."
                )
            if actual.marca_origen and not misma_marca(
                actual.marca_origen, modelo.marca
            ):
                raise PrecondicionInvalidaError(
                    f"{modelo.nombre} es de otra marca que el producto "
                    f"({actual.marca_origen})."
                )
            if (
                actual.estado is EstadoEquivalencia.APROBADA
                and actual.modelo_equipo_id == modelo.id
            ):
                raise PrecondicionInvalidaError(
                    "La equivalencia ya está aprobada con ese modelo."
                )
            if actual.estado is EstadoEquivalencia.APROBADA and motivo is None:
                raise PrecondicionInvalidaError(
                    "Corregir una equivalencia aprobada exige un motivo."
                )
            estado, modelo_id = EstadoEquivalencia.APROBADA, modelo.id
            texto = motivo or f"Aprobada por Administración: {modelo.nombre}."
        elif accion == AccionEquivalencia.DESCARTAR:
            if motivo is None:
                raise PrecondicionInvalidaError(
                    "Descartar una equivalencia exige un motivo."
                )
            if actual.estado is EstadoEquivalencia.DESCARTADA:
                raise PrecondicionInvalidaError(
                    "La equivalencia ya está descartada."
                )
            estado, modelo_id, texto = (
                EstadoEquivalencia.DESCARTADA,
                None,
                motivo,
            )
        else:
            raise PrecondicionInvalidaError(f"Acción desconocida: {accion}.")
        nueva = actual.model_copy(
            update={
                "id": str(uuid4()),
                "estado": estado,
                "modelo_equipo_id": modelo_id,
                "metodo": MetodoResolucion.MANUAL,
                "motivo": texto,
                "reemplaza_a": actual.id,
                "usuario_id": usuario.id,
                "registrada_en": contexto.ahora(),
                "vigente": True,
            }
        )
        nueva = EquivalenciaModelo.model_validate(nueva.model_dump())
        repositorio.guardar([nueva], [actual.id])
        cambios = _cambios(actual, nueva, usuario)
        if cambios and contexto.configuracion is not None:
            contexto.configuracion.registrar_cambios(cambios)
    return nueva


def listar_equivalencias(contexto: ApplicationContext) -> dict:
    """Las vigentes con el nombre de su modelo, y cuantas hay por estado."""
    repositorio = _repositorio(contexto)
    with contexto.lectura():
        equivalencias = repositorio.listar()
        modelos = {m.id: m for m in listar_modelos_administrables(contexto)}
    por_estado: dict[str, int] = {e.value: 0 for e in EstadoEquivalencia}
    for e in equivalencias:
        por_estado[e.estado.value] += 1
    return {
        "editable": True,
        "por_estado": por_estado,
        "equivalencias": [
            {
                **e.model_dump(mode="json"),
                "modelo_nombre": (
                    modelos[e.modelo_equipo_id].nombre
                    if e.modelo_equipo_id in modelos
                    else None
                ),
                "candidatos_nombres": {
                    c: modelos[c].nombre for c in e.candidatos if c in modelos
                },
            }
            for e in equivalencias
        ],
    }


def historial_equivalencia(
    contexto: ApplicationContext, clave_origen: str
) -> list[EquivalenciaModelo]:
    repositorio = _repositorio(contexto)
    with contexto.lectura():
        return repositorio.historial(FUENTE, clave_origen)


@dataclass(frozen=True)
class ModeloIdentificado:
    """El modelo tecnico de un producto de origen, si hay uno usable."""

    modelo: ModeloEquipo | None
    equivalencia: EquivalenciaModelo | None
    motivo: str


def modelo_de_producto(
    contexto: ApplicationContext, tipo_producto_id: str | None
) -> ModeloIdentificado:
    """El modelo aprobado y activo de un ``tp_id`` (DEC-AJ-37)."""
    if contexto.equivalencias_modelo is None:
        return ModeloIdentificado(
            None, None, "Sin equivalencias en este entorno."
        )
    if not (tipo_producto_id or "").strip():
        return ModeloIdentificado(
            None, None, "El producto no tiene TipoProducto de Ventas."
        )
    equivalencia = contexto.equivalencias_modelo.vigente(
        FUENTE, tipo_producto_id.strip()
    )
    if equivalencia is None:
        return ModeloIdentificado(
            None, None, "El TipoProducto todavía no tiene equivalencia."
        )
    if equivalencia.estado is not EstadoEquivalencia.APROBADA:
        return ModeloIdentificado(
            None,
            equivalencia,
            f"Equivalencia {equivalencia.estado.value.lower()}: "
            f"{equivalencia.motivo or 'sin aprobar'}",
        )
    modelos = contexto.modelos_equipo
    modelo = (
        modelos.obtener_modelo(equivalencia.modelo_equipo_id)
        if modelos
        else None
    )
    if modelo is None or not modelo.activo:
        return ModeloIdentificado(
            None,
            equivalencia,
            f"El modelo {equivalencia.modelo_equipo_id} no está activo.",
        )
    return ModeloIdentificado(
        modelo, equivalencia, f"Equivalencia aprobada: {modelo.nombre}."
    )
