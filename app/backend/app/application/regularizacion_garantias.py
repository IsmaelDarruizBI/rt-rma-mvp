"""C-02 (PO, 29/12/2026): los plazos de garantia vigentes en las Ordenes
abiertas cuya garantia todavia no se otorgo.

Con check-in OK 180 dias y NO OK 30 (``GARANTIA_CHECKIN_OK_DIAS`` y
``GARANTIA_CHECKIN_NO_OK_DIAS``, desde Configuracion), cada Orden nueva copia
los plazos al crearse (DEC-AJ-93). Las Ordenes abiertas copiaron los de
antes; esta regularizacion, una excepcion aprobada por el PO a D-G11, les
copia los vigentes una sola vez, con la regla de siempre:

- solo Ordenes abiertas de Cliente Externo, sin entregar y sin ajuste manual
  (``garantia_orden.plazos_actualizables``): no toca garantias entregadas,
  ajustes manuales autorizados (D-G7), Garantias RMA (vencimiento original,
  D-G14), Ordenes internas RT ni Ordenes POR_DETALLE;
- recalcula la garantia con ``aplicar_checkin`` (con resultado de check-in,
  la sugerida y la definitiva; sin el, sigue a definir) y la copia a los
  trabajos (``sincronizar_copias``);
- deja en el historial la accion ACC-REP-090 con los plazos anteriores y
  nuevos (auditoria);
- no emite ni modifica documentos: los emitidos quedan como estan.

Por defecto es una vista previa de solo lectura. ``aplicar=True`` registra
cada Orden en su propia transaccion, recalculada sobre la Orden bloqueada.
Idempotente: repetida, no encuentra nada que actualizar. Se ejecuta solo con
autorizacion y despues de un respaldo (docs/DESPLIEGUE_UAT.md, seccion 37).
"""

from dataclasses import dataclass, field

from app.domain.garantia import ParametrosGarantia
from app.domain.models import OrdenReparacion
from app.repositories import RepositoryError
from app.services import garantia_orden, permisos
from app.services.autorizacion import validar_actor
from app.services.exceptions import DomainError
from app.services.workflow import registrar_accion_funcional

from .contexto import ApplicationContext
from .modificacion import orden_para_modificar
from .operativa import parametros_garantia

ACCION_ACTUALIZACION_PLAZOS = "ACC-REP-090"
ACCION_ACTUALIZAR_PLAZOS_GARANTIA = "ACTUALIZAR_PLAZOS_GARANTIA"


@dataclass(frozen=True)
class GarantiaARegularizar:
    orden_id: str
    dias_ok: int
    dias_no_ok: int
    # Los definitivos: ``None`` mientras la garantia esta a definir.
    dias: int | None
    dias_nuevos: int | None


@dataclass
class ResultadoRegularizacionGarantias:
    aplicada: bool
    parametros: ParametrosGarantia
    ordenes: list[GarantiaARegularizar] = field(default_factory=list)
    actualizadas: list[str] = field(default_factory=list)
    # Las Ordenes que no se pudieron actualizar, con el motivo: no frenan a
    # las demas y se pueden reintentar (la operacion es idempotente).
    errores: dict[str, str] = field(default_factory=dict)


def candidata(
    orden: OrdenReparacion, parametros: ParametrosGarantia
) -> GarantiaARegularizar | None:
    if not garantia_orden.plazos_actualizables(orden, parametros):
        return None
    despues = garantia_orden.actualizar_plazos(orden, parametros)
    return GarantiaARegularizar(
        orden_id=orden.id,
        dias_ok=orden.garantia.dias_ok,
        dias_no_ok=orden.garantia.dias_no_ok,
        dias=orden.garantia.dias,
        dias_nuevos=despues.garantia.dias,
    )


def regularizar_plazos_de_garantia(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    aplicar: bool = False,
) -> ResultadoRegularizacionGarantias:
    """Vista previa (por defecto) o aplicacion de la regularizacion."""
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    # Cambia la garantia de Ordenes reales: solo quien administra los
    # parametros (Administracion por omision), activo.
    validar_actor(usuario, permisos.CONFIGURACION_ADMINISTRAR)
    parametros = parametros_garantia(contexto)
    with contexto.lectura():
        ordenes = [
            encontrada
            for orden in contexto.ordenes.listar_abiertas()
            if (encontrada := candidata(orden, parametros)) is not None
        ]
    resultado = ResultadoRegularizacionGarantias(
        aplicada=aplicar, parametros=parametros, ordenes=ordenes
    )
    if not aplicar:
        return resultado
    for encontrada in ordenes:
        try:
            if _regularizar_orden(
                contexto, encontrada.orden_id, usuario.id, parametros
            ):
                resultado.actualizadas.append(encontrada.orden_id)
        except (DomainError, RepositoryError) as error:
            resultado.errores[encontrada.orden_id] = str(error)
    return resultado


def _texto(dias: int | None) -> str:
    return "a definir" if dias is None else f"{dias} días"


def _regularizar_orden(
    contexto: ApplicationContext,
    orden_id: str,
    usuario_id: str,
    parametros: ParametrosGarantia,
) -> bool:
    """Una Orden, en su transaccion: se vuelve a evaluar sobre la Orden ya
    bloqueada (pudo cambiar desde la vista previa)."""
    fecha = contexto.ahora()
    with (
        contexto.transaccion(),
        orden_para_modificar(contexto, orden_id) as antes,
    ):
        vigente = candidata(antes, parametros)
        if vigente is None:
            return False
        despues = garantia_orden.actualizar_plazos(antes, parametros)
        despues = registrar_accion_funcional(
            despues,
            accion_id=ACCION_ACTUALIZACION_PLAZOS,
            accion=ACCION_ACTUALIZAR_PLAZOS_GARANTIA,
            fecha=fecha,
            usuario_id=usuario_id,
            observacion=(
                "Plazos de garantía actualizados a los vigentes (C-02): "
                f"check-in OK {vigente.dias_ok} -> {parametros.dias_ok} "
                f"días, NO OK {vigente.dias_no_ok} -> "
                f"{parametros.dias_no_ok} días. Garantía: "
                f"{_texto(vigente.dias)} -> {_texto(vigente.dias_nuevos)}."
            ),
        )
        contexto.ordenes.guardar(despues)
        return True
