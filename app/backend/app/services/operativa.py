"""Reglas de la configuracion operativa (DEC-MI-13, 14 y 15).

- Un motivo de catalogo se valida por tipo y vigencia; «Otro» (o cualquier
  motivo que lo exija) pide descripcion. El texto que se registra copia el
  nombre del motivo: lo historico conserva su significado.
- Sin motivo de catalogo se admite el texto libre de siempre.
- Administracion da de alta, edita o desactiva motivos y cambia parametros,
  con auditoria.
- Seguimiento de un retiro demorado: lo registra quien tiene el permiso, con
  una nota; la Orden no cambia de estado.
"""

import re
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal

from app.domain.garantia import GARANTIA_MAXIMA_DIAS
from app.domain.models import (
    CambioConfiguracion,
    EntidadConfiguracion,
    Insumo,
    MedioPago,
    OrdenReparacion,
    Usuario,
)
from app.domain.models.operativa import (
    PARAMETRO_PLAZO_RETIRO,
    PARAMETROS_GARANTIA,
    MotivoOperativo,
    SeguimientoRetiro,
    TipoMotivo,
)
from app.domain.retiro import fecha_lista_para_retirar

from . import permisos
from .autorizacion import validar_alguno_de, validar_cambio_de_catalogo
from .configuracion import texto
from .exceptions import PrecondicionInvalidaError

CAMPOS_MOTIVO = ("nombre", "activo", "requiere_descripcion")


def texto_de_motivo(
    motivos: Iterable[MotivoOperativo],
    tipo: TipoMotivo,
    codigo: str | None,
    descripcion: str | None,
) -> str:
    """El texto que se registra para un motivo elegido (o el texto libre)."""
    if codigo is None:
        # Texto libre: lo valida la regla de cada caso, como siempre.
        return descripcion or ""
    descripcion = (descripcion or "").strip()
    motivo = next(
        (m for m in motivos if m.codigo == codigo and m.tipo is tipo), None
    )
    if motivo is None:
        raise PrecondicionInvalidaError(
            f"No existe el motivo {codigo} para {tipo.value.lower()}."
        )
    if not motivo.activo:
        raise PrecondicionInvalidaError(f"El motivo {codigo} no esta vigente.")
    if motivo.requiere_descripcion and not descripcion:
        raise PrecondicionInvalidaError(
            f"El motivo «{motivo.nombre}» exige una descripcion."
        )
    return f"{motivo.nombre}: {descripcion}" if descripcion else motivo.nombre


def cambios_de_motivo(
    anterior: MotivoOperativo | None,
    nuevo: MotivoOperativo,
    *,
    usuario: Usuario,
    fecha: datetime,
) -> list[CambioConfiguracion]:
    validar_alguno_de(usuario, permisos.MOTIVO_GESTIONAR)
    if anterior is not None and anterior.tipo is not nuevo.tipo:
        raise PrecondicionInvalidaError("El tipo de un motivo no cambia.")
    cambios = [
        CambioConfiguracion(
            entidad=EntidadConfiguracion.MOTIVO,
            clave=nuevo.codigo,
            campo=campo,
            valor_anterior=texto(getattr(anterior, campo))
            if anterior
            else None,
            valor_nuevo=texto(getattr(nuevo, campo)),
            usuario_id=usuario.id,
            fecha=fecha,
        )
        for campo in CAMPOS_MOTIVO
        if anterior is None
        or texto(getattr(anterior, campo)) != texto(getattr(nuevo, campo))
    ]
    if not cambios:
        raise PrecondicionInvalidaError(
            f"El motivo {nuevo.codigo} ya tiene esos valores: no hay cambios."
        )
    return cambios


def cambio_de_parametro(
    clave: str,
    anterior: str | None,
    nuevo: str,
    *,
    usuario: Usuario,
    fecha: datetime,
) -> CambioConfiguracion:
    validar_alguno_de(usuario, permisos.CONFIGURACION_ADMINISTRAR)
    nuevo = (nuevo or "").strip()
    if clave == PARAMETRO_PLAZO_RETIRO:
        if not nuevo.isdigit() or int(nuevo) < 1:
            raise PrecondicionInvalidaError(
                "El plazo de retiro es una cantidad entera de dias, mayor "
                "que cero."
            )
        nuevo = str(int(nuevo))
    if clave in PARAMETROS_GARANTIA:
        # DEC-AJ-93: el mismo tope que un ajuste manual.
        # Solo digitos ASCII: isdigit() acepta otros (p. ej. 'Â²') que
        # int() rechaza.
        if (
            re.fullmatch(r"\d+", nuevo, re.ASCII) is None
            or int(nuevo) > GARANTIA_MAXIMA_DIAS
        ):
            raise PrecondicionInvalidaError(
                "La garantia es una cantidad entera de dias, entre 0 y "
                f"{GARANTIA_MAXIMA_DIAS}."
            )
        nuevo = str(int(nuevo))
    if anterior == nuevo:
        raise PrecondicionInvalidaError(
            f"El parametro {clave} ya tiene ese valor: no hay cambios."
        )
    return CambioConfiguracion(
        entidad=EntidadConfiguracion.PARAMETRO,
        clave=clave,
        campo="valor",
        valor_anterior=anterior,
        valor_nuevo=nuevo,
        usuario_id=usuario.id,
        fecha=fecha,
    )


def cambio_de_recargo(
    medio: MedioPago,
    porcentaje: Decimal,
    *,
    usuario: Usuario,
    fecha: datetime,
) -> CambioConfiguracion:
    """UX-08: Administracion cambia el recargo porcentual de un medio de
    pago. Solo rige para los cobros siguientes: los pagos registrados
    conservan la copia del recargo que se les aplico."""
    validar_alguno_de(usuario, permisos.CONFIGURACION_ADMINISTRAR)
    if porcentaje < 0 or porcentaje > 100:
        raise PrecondicionInvalidaError(
            "El recargo es un porcentaje entre 0 y 100."
        )
    if porcentaje != porcentaje.quantize(Decimal("0.01")):
        raise PrecondicionInvalidaError(
            "El recargo admite hasta dos decimales."
        )
    if porcentaje == medio.recargo_porcentaje:
        raise PrecondicionInvalidaError(
            f"El medio {medio.id} ya tiene ese recargo: no hay cambios."
        )
    return CambioConfiguracion(
        entidad=EntidadConfiguracion.MEDIO_PAGO,
        clave=medio.id,
        campo="recargo_porcentaje",
        valor_anterior=texto(medio.recargo_porcentaje),
        valor_nuevo=texto(porcentaje),
        usuario_id=usuario.id,
        fecha=fecha,
    )


def registrar_seguimiento_retiro(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    nota: str,
    canal: str | None = None,
) -> OrdenReparacion:
    """Un seguimiento del retiro (DEC-MI-14): con la Orden lista para
    retirar y el equipo todavia en el local (DEC-AJ-03: no exige el aviso).
    No cambia el estado."""
    validar_alguno_de(usuario, permisos.RETIRO_SEGUIMIENTO)
    nota = (nota or "").strip()
    if not nota:
        raise PrecondicionInvalidaError("El seguimiento exige una nota.")
    if orden.esta_cerrada or orden.entrega is not None:
        raise PrecondicionInvalidaError(
            "El equipo ya se entrego: no hay retiro que seguir."
        )
    if fecha_lista_para_retirar(orden) is None:
        raise PrecondicionInvalidaError(
            "La Orden todavia no esta lista para retirar."
        )
    nueva = orden.model_copy(deep=True)
    nueva.seguimientos_retiro.append(
        SeguimientoRetiro(
            usuario_id=usuario.id,
            fecha=fecha,
            nota=nota,
            canal=(canal or "").strip() or None,
        )
    )
    nueva.updated_at = fecha
    return nueva


CAMPOS_INSUMO = (
    "codigo",
    "nombre",
    "unidad",
    "activo",
    "control",
    "precio",
    "stock_minimo",
    # DEC-AJ-14: clasificacion y compatibilidad (codigos CAT, FAB y MOD).
    "categoria",
    "fabricante",
    "variante",
    "codigo_fabricante",
    "compatibilidad",
    # DEC-AJ-51 a 53: Clase, marca del equipo y compatibilidades pendientes.
    "clase",
    "marca_equipo",
    "compatibilidad_pendiente",
)

# Campo de la auditoria -> atributo del insumo, cuando difieren.
_ATRIBUTO_INSUMO = {
    "categoria": "categoria_id",
    "fabricante": "fabricante_id",
    "compatibilidad": "modelos_compatibles",
    "compatibilidad_pendiente": "modelos_pendientes",
}


def _texto_insumo(insumo: Insumo, campo: str) -> str | None:
    """Como lo guarda la auditoria. El stock minimo con sus decimales
    (hasta tres, sin ceros de mas): ``texto`` redondea a dos. La
    compatibilidad, los codigos MOD ordenados y separados por coma; vacia
    (universal) es ``None``."""
    valor = getattr(insumo, _ATRIBUTO_INSUMO.get(campo, campo))
    if campo in ("compatibilidad", "compatibilidad_pendiente"):
        return ", ".join(sorted(valor)) or None
    if campo == "clase":
        return valor.value
    if campo == "stock_minimo" and valor is not None:
        return format(valor.quantize(Decimal("0.001")).normalize(), "f")
    return texto(valor)


def validar_stock_minimo(stock_minimo: Decimal | None) -> None:
    """DEC-AJ-11: opcional, mayor o igual a cero y con hasta tres decimales
    (los que guarda la base, como el stock)."""
    if stock_minimo is None:
        return
    if not stock_minimo.is_finite() or stock_minimo < 0:
        raise PrecondicionInvalidaError(
            "El stock minimo es un numero mayor o igual a cero."
        )
    if stock_minimo != stock_minimo.quantize(Decimal("0.001")):
        raise PrecondicionInvalidaError(
            "El stock minimo admite hasta tres decimales."
        )


def cambios_de_insumo(
    anterior: Insumo | None,
    nuevo: Insumo,
    *,
    usuario: Usuario,
    fecha: datetime,
) -> list[CambioConfiguracion]:
    """Alta o edicion de un insumo (DEC-MI-13). El stock no se edita aca:
    solo cambia con movimientos del inventario. El precio exige ademas
    ``PRECIOS_GESTIONAR`` (D3) cuando se fija o cambia. El stock minimo
    (DEC-AJ-11) va con el permiso de editar insumos y queda auditado como
    un campo mas. VAL-11: crear, editar o desactivar segun el cambio."""
    validar_cambio_de_catalogo(
        usuario,
        permisos.INSUMOS,
        alta=anterior is None,
        cambiados=(
            campo
            for campo in CAMPOS_INSUMO
            if anterior is not None
            and _texto_insumo(anterior, campo) != _texto_insumo(nuevo, campo)
        ),
    )
    if nuevo.precio is not None and nuevo.precio != nuevo.precio.quantize(
        Decimal("0.01")
    ):
        # QA B, M1: la base guarda dos decimales; uno mas cambiaria el
        # precio por redondeo sin pasar por PRECIOS_GESTIONAR.
        raise PrecondicionInvalidaError(
            "El precio admite hasta dos decimales."
        )
    if texto(anterior.precio if anterior else None) != texto(nuevo.precio):
        validar_alguno_de(usuario, permisos.PRECIOS_GESTIONAR)
    validar_stock_minimo(nuevo.stock_minimo)
    if not nuevo.id.strip() or not nuevo.codigo.strip():
        raise PrecondicionInvalidaError(
            "El insumo necesita un identificador y un codigo."
        )
    if not nuevo.nombre.strip():
        raise PrecondicionInvalidaError("El insumo necesita un nombre.")
    cambios = [
        CambioConfiguracion(
            entidad=EntidadConfiguracion.INSUMO,
            clave=nuevo.id,
            campo=campo,
            valor_anterior=(
                _texto_insumo(anterior, campo) if anterior else None
            ),
            valor_nuevo=_texto_insumo(nuevo, campo),
            usuario_id=usuario.id,
            fecha=fecha,
        )
        for campo in CAMPOS_INSUMO
        if (
            anterior is None
            and _texto_insumo(nuevo, campo) is not None
            # La Clase por defecto (REPUESTO) no se audita en el alta.
            and not (campo == "clase" and nuevo.clase.value == "REPUESTO")
        )
        or (
            anterior is not None
            and _texto_insumo(anterior, campo) != _texto_insumo(nuevo, campo)
        )
    ]
    if not cambios:
        raise PrecondicionInvalidaError(
            f"El insumo {nuevo.id} ya tiene esos valores: no hay cambios."
        )
    return cambios
