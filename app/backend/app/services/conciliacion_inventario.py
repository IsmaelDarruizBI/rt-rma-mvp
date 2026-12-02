"""Motor de la conciliacion de inventario con un recuento fisico
(DEC-AJ-59 a 67; diseño: docs/ajuste-inventario-pdf-discovery.md).

Funciones puras: reciben el recuento ya leido (``RecuentoLeido``, sin
importar su formato) y el estado del inventario leido en un solo instante, y
devuelven el plan completo. No leen ni escriben la base.

Por cada producto del universo (todo ``rma.insumo``):

    C  = contada              cantidad del recuento; 0 si esta ausente
    F  = fisico actual
    R  = reservado actual
    M  = posteriores          efecto en el fisico de los movimientos
                              registrados despues del corte que no son de
                              una conciliacion aplicada
    T  = teorico al corte     F - M  (0 si el producto se creo despues del
                              corte: entonces M = F)
    D  = diferencia           C - T
    F' = fisico final         F + D = C + M

Una conciliacion es completa y atomica: con cualquier excepcion
bloqueante el plan no es aplicable. Los productos ausentes cuentan cero
(DEC-AJ-62) y la vista previa los muestra aparte (DEC-AJ-67).
"""

import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone, tzinfo
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from app.domain.models.recuento import FilaRecuento, RecuentoLeido, clave_sku

from .exceptions import PrecondicionInvalidaError

VERSION_FORMULAS = 1
CERO = Decimal(0)
CIEN = Decimal(100)


class RecuentoInvalidoError(PrecondicionInvalidaError):
    """El recuento no se puede usar (archivo ilegible, sin fecha...): 409 con
    un codigo propio para la pantalla."""

    def __init__(
        self, codigo: str, mensaje: str, detalles: list[str] | None = None
    ):
        texto = mensaje if not detalles else mensaje + " " + " ".join(detalles)
        super().__init__(texto)
        self.codigo = codigo
        self.detalles = list(detalles or [])


class EstadoLinea(StrEnum):
    SIN_DIFERENCIA = "SIN_DIFERENCIA"
    AJUSTE_POSITIVO = "AJUSTE_POSITIVO"
    AJUSTE_NEGATIVO = "AJUSTE_NEGATIVO"
    EXCLUIDA = "EXCLUIDA"


class Excepcion(StrEnum):
    """Bloqueantes (DEC-AJ-63): con cualquiera, el plan no se aplica."""

    # Del archivo o del corte
    ARCHIVO_YA_APLICADO = "ARCHIVO_YA_APLICADO"
    CORTE_NO_POSTERIOR = "CORTE_NO_POSTERIOR"
    CORTE_FUTURO = "CORTE_FUTURO"
    CORTE_SIN_JUSTIFICACION = "CORTE_SIN_JUSTIFICACION"
    CARGA_INICIAL_SIN_REGISTRAR = "CARGA_INICIAL_SIN_REGISTRAR"
    SIN_COINCIDENCIAS = "SIN_COINCIDENCIAS"
    # De una fila o un producto
    SKU_DESCONOCIDO = "SKU_DESCONOCIDO"
    SKU_DUPLICADO = "SKU_DUPLICADO"
    SKU_AMBIGUO = "SKU_AMBIGUO"
    EXCLUSION_CON_PRODUCTO = "EXCLUSION_CON_PRODUCTO"
    FISICO_FINAL_NEGATIVO = "FISICO_FINAL_NEGATIVO"
    FISICO_FINAL_BAJO_RESERVADO = "FISICO_FINAL_BAJO_RESERVADO"
    PRODUCTO_INACTIVO_CON_DIFERENCIA = "PRODUCTO_INACTIVO_CON_DIFERENCIA"
    REQUIERE_DETALLE_DE_LOTE = "REQUIERE_DETALLE_DE_LOTE"
    # Del registro de la carga inicial (CONC-0000, DEC-AJ-68)
    SIN_CARGA_INICIAL = "SIN_CARGA_INICIAL"
    CARGA_INICIAL_NO_ES_PRIMERA = "CARGA_INICIAL_NO_ES_PRIMERA"
    CARGA_INICIAL_ORIGEN_INVALIDO = "CARGA_INICIAL_ORIGEN_INVALIDO"
    CARGA_INICIAL_INCONSISTENTE = "CARGA_INICIAL_INCONSISTENTE"


_SUGERENCIAS = {
    Excepcion.ARCHIVO_YA_APLICADO: (
        "Este archivo ya se aplicó: consultá esa conciliación en el historial."
    ),
    Excepcion.CORTE_NO_POSTERIOR: (
        "La fecha del recuento tiene que ser posterior a la de la última "
        "conciliación."
    ),
    Excepcion.CORTE_FUTURO: (
        "La fecha del recuento no puede ser posterior a ahora."
    ),
    Excepcion.CORTE_SIN_JUSTIFICACION: (
        "Si corregís la fecha del recuento, o si el PDF no la tiene y la "
        "indicás a mano, explicá el motivo."
    ),
    Excepcion.CARGA_INICIAL_SIN_REGISTRAR: (
        "Registrá primero la carga inicial como conciliación CONC-0000."
    ),
    Excepcion.SIN_COINCIDENCIAS: (
        "Ningún SKU coincide con un producto: revisá que sea el recuento de "
        "este inventario."
    ),
    Excepcion.SKU_DESCONOCIDO: (
        "Si es un producto, dalo de alta en Configuración → Productos con "
        "ese SKU; si es un servicio, agregalo a las exclusiones. Después, "
        "repetí la vista previa."
    ),
    Excepcion.SKU_DUPLICADO: (
        "Corregí el recuento en el sistema de gestión y generá el PDF de "
        "nuevo."
    ),
    Excepcion.SKU_AMBIGUO: (
        "Dos productos tienen ese código salvo mayúsculas: corregí uno en "
        "Productos."
    ),
    Excepcion.EXCLUSION_CON_PRODUCTO: (
        "El SKU excluido es ahora un producto: desactivá la exclusión."
    ),
    Excepcion.FISICO_FINAL_NEGATIVO: (
        "Revisá la fecha del recuento y los movimientos posteriores."
    ),
    Excepcion.FISICO_FINAL_BAJO_RESERVADO: (
        "Regularizá las reservas (sustituí la pieza o terminá el trabajo) "
        "o revisá el recuento, que incluye las piezas reservadas."
    ),
    Excepcion.PRODUCTO_INACTIVO_CON_DIFERENCIA: (
        "Regularizá el producto (reactivalo en Productos o revisá el "
        "recuento)."
    ),
    Excepcion.REQUIERE_DETALLE_DE_LOTE: (
        "El recuento no informa lotes: resolvé la diferencia del producto "
        "controlado por lote o serie antes de conciliar."
    ),
    Excepcion.SIN_CARGA_INICIAL: (
        "No hay ingresos de la carga inicial para registrar: CONC-0000 no "
        "crea movimientos."
    ),
    Excepcion.CARGA_INICIAL_NO_ES_PRIMERA: (
        "La carga inicial solo puede ser la primera conciliación."
    ),
    Excepcion.CARGA_INICIAL_ORIGEN_INVALIDO: (
        "Revisá ese ingreso: no tiene el origen de la carga inicial."
    ),
    Excepcion.CARGA_INICIAL_INCONSISTENTE: (
        "El recuento y la carga inicial tienen que coincidir producto por "
        "producto: revisá la carga o el PDF."
    ),
}


# --- Datos de entrada (leidos en un solo instante) -------------------------


@dataclass(frozen=True)
class ProductoAlCorte:
    """Un producto con su clasificacion y su stock, y M desde el corte."""

    id: str  # clave INS-NNN
    codigo: str  # SKU
    nombre: str
    activo: bool
    control: str  # SIN_LOTE, LOTE o SERIE
    clase: str
    categoria: str | None
    subcategoria: str | None
    marca_fabricante: str | None
    creado_en: datetime
    fisico: Decimal
    reservado: Decimal
    posteriores: Decimal  # M


@dataclass(frozen=True)
class ExclusionVigente:
    id: str
    sku: str
    tipo: str
    motivo: str


@dataclass(frozen=True)
class ConciliacionPrevia:
    codigo: str
    corte: datetime
    huella_archivo: str


# --- Resultado -------------------------------------------------------------


@dataclass(frozen=True)
class ExcepcionPlan:
    codigo: str
    mensaje: str
    sugerencia: str
    fila: int | None = None
    sku: str | None = None
    producto: str | None = None


@dataclass(frozen=True)
class LineaPlan:
    numero: int
    estado: str
    presente_en_archivo: bool
    fila_archivo: int | None
    sku_archivo: str | None
    nombre_archivo: str | None
    categoria_archivo: str | None
    exclusion_id: str | None = None
    producto_id: str | None = None
    producto_codigo: str | None = None
    producto_nombre: str | None = None
    clase: str | None = None
    categoria: str | None = None
    subcategoria: str | None = None
    marca_fabricante: str | None = None
    activo: bool | None = None
    control: str | None = None
    creado_despues_del_corte: bool | None = None
    contada: Decimal | None = None
    teorico_al_corte: Decimal | None = None
    diferencia: Decimal | None = None
    diferencia_porcentual: Decimal | None = None
    movimientos_posteriores: Decimal | None = None
    fisico_antes: Decimal | None = None
    reservado: Decimal | None = None
    disponible_antes: Decimal | None = None
    fisico_despues: Decimal | None = None
    # DEC-AJ-67: cero explicito (figura con 0) o cero por ausencia
    cero_por_ausencia: bool = False
    cero_explicito: bool = False
    excepciones: tuple[str, ...] = ()
    # Exclusion aplicada (copiada al snapshot: no depende de cambios
    # posteriores) y movimientos existentes que la linea vincula (solo la
    # carga inicial, CONC-0000).
    exclusion_sku: str | None = None
    exclusion_motivo: str | None = None
    movimientos_vinculados: tuple[str, ...] = ()


@dataclass
class PlanConciliacion:
    huella_archivo: str
    corte: datetime
    generado_en: datetime | None
    corte_motivo: str | None
    aplicable: bool
    lineas: list[LineaPlan] = field(default_factory=list)
    excepciones: list[ExcepcionPlan] = field(default_factory=list)
    indicadores: dict = field(default_factory=dict)
    ausencias: dict = field(default_factory=dict)
    conciliacion_aplicada: str | None = None
    huella: str = ""

    def json(self) -> dict:
        datos = asdict(self)
        return json.loads(json.dumps(datos, default=_serializar))


def _serializar(valor):
    if isinstance(valor, Decimal):
        return (
            format(valor.normalize(), "f")
            if valor == valor.to_integral()
            else str(valor)
        )
    if isinstance(valor, datetime):
        return valor.isoformat()
    raise TypeError(type(valor).__name__)


def _redondear(valor: Decimal) -> Decimal:
    return valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _porcentaje(parte: int | Decimal, total: int | Decimal) -> Decimal | None:
    if not total:
        return None
    return _redondear(Decimal(parte) * CIEN / Decimal(total))


def diferencia_porcentual(
    diferencia: Decimal | None, teorico: Decimal | None
) -> Decimal | None:
    """D / T x 100, a dos decimales; ``None`` si T <= 0 (§9.1: no es
    100 % ni infinito). La usan el plan y el historial."""
    if diferencia is None or teorico is None or teorico <= 0:
        return None
    return _redondear(diferencia * CIEN / teorico)


def ceros(
    presente: bool | None, contada: Decimal | None, con_producto: bool
) -> tuple[bool, bool]:
    """(cero por ausencia, cero explicito) de una linea con producto
    (DEC-AJ-67). La usan el plan y el historial."""
    if not con_producto:
        return False, False
    return (not presente), bool(presente) and contada == 0


# --- Motor -----------------------------------------------------------------


def planificar(
    recuento: RecuentoLeido,
    *,
    corte: datetime,
    corte_motivo: str | None,
    generado_en: datetime | None,
    productos: list[ProductoAlCorte],
    exclusiones: list[ExclusionVigente],
    previas: list[ConciliacionPrevia],
    carga_inicial_sin_registrar: int,
    ahora: datetime,
) -> PlanConciliacion:
    """El plan completo de la conciliacion, con su huella. ``corte``,
    ``generado_en`` (la fecha del documento) y ``ahora`` llevan zona."""
    motivo = (corte_motivo or "").strip() or None
    excepciones: list[ExcepcionPlan] = []

    def excepcion(codigo: Excepcion, mensaje: str, **donde) -> None:
        excepciones.append(
            ExcepcionPlan(codigo.value, mensaje, _SUGERENCIAS[codigo], **donde)
        )

    plan = PlanConciliacion(
        huella_archivo=recuento.huella,
        corte=corte,
        generado_en=generado_en,
        corte_motivo=motivo,
        aplicable=False,
    )
    ya = next(
        (p for p in previas if p.huella_archivo == recuento.huella), None
    )
    if ya is not None:
        # §4.3: un archivo aplicado no se vuelve a planificar.
        plan.conciliacion_aplicada = ya.codigo
        excepcion(
            Excepcion.ARCHIVO_YA_APLICADO,
            f"Este archivo ya se aplicó en {ya.codigo}.",
        )
        plan.excepciones = excepciones
        plan.huella = _huella(plan, productos, exclusiones, previas)
        return plan

    # --- Corte -------------------------------------------------------------
    ultima = max(previas, key=lambda p: p.corte, default=None)
    if ultima is not None and corte <= ultima.corte:
        excepcion(
            Excepcion.CORTE_NO_POSTERIOR,
            f"El recuento es del {corte.isoformat()} y la última conciliación "
            f"({ultima.codigo}) es del {ultima.corte.isoformat()}.",
        )
    if corte > ahora:
        excepcion(
            Excepcion.CORTE_FUTURO,
            "La fecha del recuento es posterior a ahora.",
        )
    if motivo is None and generado_en is None:
        # DEC-AJ-68: sin fecha en el PDF, la fecha manual exige motivo.
        excepcion(
            Excepcion.CORTE_SIN_JUSTIFICACION,
            "El PDF no dice cuándo se generó y la fecha indicada no tiene "
            "motivo.",
        )
    elif motivo is None and corte != generado_en:
        excepcion(
            Excepcion.CORTE_SIN_JUSTIFICACION,
            (
                "La fecha del recuento difiere de la de generación del PDF "
                "sin motivo."
            ),
        )
    if carga_inicial_sin_registrar:
        excepcion(
            Excepcion.CARGA_INICIAL_SIN_REGISTRAR,
            f"Hay {carga_inicial_sin_registrar} ingresos de la carga "
            "inicial sin registrar como conciliación: contarlos como "
            "posteriores al corte duplicaría el stock inicial.",
        )

    # --- Correspondencia SKU -> producto o exclusion -----------------------
    por_clave: dict[str, list[ProductoAlCorte]] = {}
    for producto in productos:
        por_clave.setdefault(clave_sku(producto.codigo), []).append(producto)
    excluidas = {clave_sku(e.sku): e for e in exclusiones}
    repetidas = recuento.duplicados()

    filas_de: dict[str, FilaRecuento] = {}  # producto -> su fila
    lineas_excluidas: list[tuple[FilaRecuento, ExclusionVigente]] = []
    coincidencias = 0
    for fila in recuento.filas:
        clave = clave_sku(fila.sku)
        donde = {"fila": fila.numero, "sku": fila.sku}
        if clave in repetidas:
            excepcion(
                Excepcion.SKU_DUPLICADO,
                f"El SKU {fila.sku} figura en las filas "
                f"{', '.join(map(str, repetidas[clave]))}.",
                **donde,
            )
        candidatos = por_clave.get(clave, [])
        if len(candidatos) > 1:
            excepcion(
                Excepcion.SKU_AMBIGUO,
                f"El SKU {fila.sku} coincide con "
                f"{', '.join(p.id for p in candidatos)}.",
                **donde,
            )
            continue
        if candidatos:
            coincidencias += 1
            (producto,) = candidatos
            if clave in excluidas:
                excepcion(
                    Excepcion.EXCLUSION_CON_PRODUCTO,
                    (
                        f"El SKU {fila.sku} está excluido y es el código de "
                        f"{producto.id}."
                    ),
                    producto=producto.id,
                    **donde,
                )
            filas_de.setdefault(producto.id, fila)
            continue
        if clave in excluidas:
            lineas_excluidas.append((fila, excluidas[clave]))
            continue
        excepcion(
            Excepcion.SKU_DESCONOCIDO,
            (
                f"El SKU {fila.sku} («{fila.nombre}») no es un producto ni "
                "una exclusión."
            ),
            **donde,
        )
    if recuento.filas and not coincidencias:
        excepcion(
            Excepcion.SIN_COINCIDENCIAS,
            "Ninguna fila del recuento coincide con un producto del "
            "inventario.",
        )

    # --- Lineas por producto (todo el universo) ------------------------------
    lineas: list[LineaPlan] = []
    for producto in sorted(productos, key=lambda p: p.id):
        fila = filas_de.get(producto.id)
        contada = Decimal(fila.cantidad) if fila else CERO
        # QA M-1: T = F - M siempre, con la M de la base. Un producto creado
        # despues del corte tiene todos sus movimientos despues del corte,
        # asi que su M ya es F y su teorico es cero (DEC-AJ-67); salvo los
        # movimientos de una conciliacion previa (la carga inicial), cuya
        # fecha efectiva es su corte: forzar M = F los duplicaria.
        creado_despues = producto.creado_en > corte
        posteriores = producto.posteriores
        teorico = producto.fisico - posteriores
        diferencia = contada - teorico
        final = contada + posteriores
        codigos: list[Excepcion] = []
        if diferencia and not producto.activo:
            codigos.append(Excepcion.PRODUCTO_INACTIVO_CON_DIFERENCIA)
        if diferencia and producto.control != "SIN_LOTE":
            codigos.append(Excepcion.REQUIERE_DETALLE_DE_LOTE)
        if final < 0:
            codigos.append(Excepcion.FISICO_FINAL_NEGATIVO)
        elif final < producto.reservado:
            codigos.append(Excepcion.FISICO_FINAL_BAJO_RESERVADO)
        for codigo in codigos:
            excepcion(
                codigo,
                _mensaje_producto(codigo, producto, teorico, contada, final),
                producto=producto.id,
                fila=fila.numero if fila else None,
                sku=producto.codigo,
            )
        estado = (
            EstadoLinea.SIN_DIFERENCIA
            if diferencia == 0
            else EstadoLinea.AJUSTE_POSITIVO
            if diferencia > 0
            else EstadoLinea.AJUSTE_NEGATIVO
        )
        lineas.append(
            LineaPlan(
                numero=0,
                estado=estado.value,
                presente_en_archivo=fila is not None,
                fila_archivo=fila.numero if fila else None,
                sku_archivo=fila.sku if fila else None,
                nombre_archivo=fila.nombre if fila else None,
                categoria_archivo=fila.categoria if fila else None,
                producto_id=producto.id,
                producto_codigo=producto.codigo,
                producto_nombre=producto.nombre,
                clase=producto.clase,
                categoria=producto.categoria,
                subcategoria=producto.subcategoria,
                marca_fabricante=producto.marca_fabricante,
                activo=producto.activo,
                control=producto.control,
                creado_despues_del_corte=creado_despues,
                contada=contada,
                teorico_al_corte=teorico,
                diferencia=diferencia,
                diferencia_porcentual=diferencia_porcentual(
                    diferencia, teorico
                ),
                movimientos_posteriores=posteriores,
                fisico_antes=producto.fisico,
                reservado=producto.reservado,
                disponible_antes=producto.fisico - producto.reservado,
                fisico_despues=final,
                cero_por_ausencia=ceros(
                    fila is not None, contada, True
                )[0],
                cero_explicito=ceros(fila is not None, contada, True)[1],
                excepciones=tuple(c.value for c in codigos),
            )
        )
    for fila, exclusion in sorted(
        lineas_excluidas, key=lambda par: par[0].numero
    ):
        lineas.append(
            LineaPlan(
                numero=0,
                estado=EstadoLinea.EXCLUIDA.value,
                presente_en_archivo=True,
                fila_archivo=fila.numero,
                sku_archivo=fila.sku,
                nombre_archivo=fila.nombre,
                categoria_archivo=fila.categoria,
                exclusion_id=exclusion.id,
                exclusion_sku=exclusion.sku,
                exclusion_motivo=exclusion.motivo,
                contada=Decimal(fila.cantidad),
            )
        )
    plan.lineas = [
        LineaPlan(**{**asdict(linea), "numero": i})
        for i, linea in enumerate(lineas, 1)
    ]
    plan.excepciones = excepciones
    plan.indicadores = indicadores(plan.lineas, excepciones)
    plan.ausencias = ausencias(plan.lineas)
    plan.aplicable = not excepciones
    plan.huella = _huella(plan, productos, exclusiones, previas)
    return plan


def _n(valor: Decimal) -> str:
    """Una cantidad legible en un mensaje: «-1», no «-1.000» (QA etapa 4)."""
    texto = format(Decimal(valor).normalize(), "f")
    return "0" if texto in ("-0", "0") else texto


def _mensaje_producto(codigo, producto, teorico, contada, final) -> str:
    base = f"{producto.id} ({producto.codigo})"
    teorico, contada, final = _n(teorico), _n(contada), _n(final)
    if codigo is Excepcion.PRODUCTO_INACTIVO_CON_DIFERENCIA:
        return (
            f"{base} está inactivo y el recuento lo cambia de {teorico} a "
            f"{contada}."
        )
    if codigo is Excepcion.REQUIERE_DETALLE_DE_LOTE:
        return (
            f"{base} se controla por {producto.control.lower()} y tiene "
            f"diferencia ({teorico} → {contada})."
        )
    if codigo is Excepcion.FISICO_FINAL_NEGATIVO:
        return f"{base} quedaría con físico {final}."
    return (
        f"{base} quedaría con físico {final}, por debajo de lo reservado "
        f"({_n(producto.reservado)})."
    )


# --- Carga inicial: CONC-0000 (DEC-AJ-67 y 68) -----------------------------

_REFERENCIA_INICIAL = re.compile(r"INV-INICIAL-([0-9]{4}-[0-9]{2}-[0-9]{2})")


@dataclass(frozen=True)
class IngresoInicial:
    """Un INGRESO de la carga inicial sin vincular (``INV-INICIAL-…``)."""

    movimiento: str  # codigo MST-…
    producto_id: str  # clave INS-…
    cantidad: Decimal
    referencia: str
    motivo: str | None
    registrado_en: datetime  # con zona
    lote: str | None = None


def planificar_carga_inicial(
    recuento: RecuentoLeido,
    *,
    corte: datetime,
    corte_motivo: str | None,
    generado_en: datetime | None,
    productos: list[ProductoAlCorte],
    exclusiones: list[ExclusionVigente],
    previas: list[ConciliacionPrevia],
    ingresos: list[IngresoInicial],
    ahora: datetime,
    zona: tzinfo,
) -> PlanConciliacion:
    """El plan de CONC-0000: registra la carga inicial ya hecha como la
    primera conciliacion, SIN crear ni modificar movimientos.

    Los ingresos de la carga pasan a tener como fecha efectiva el corte: se
    sacan de M y el teorico al corte los incluye. Con eso el recuento tiene
    que coincidir con el stock al corte en todos los productos (D = 0);
    cualquier diferencia bloquea (``CARGA_INICIAL_INCONSISTENTE``). Cada
    linea vincula los ingresos de su producto.

    Origen exigido de cada ingreso: tipo INGRESO (lo filtra la lectura),
    referencia ``INV-INICIAL-<AAAA-MM-DD>`` igual para todos y con la fecha
    del corte (en la zona del negocio), sin lote y uno por producto. Las
    demas reglas del motor (SKU desconocidos, duplicados, ausentes, corte
    futuro o sin motivo...) rigen igual."""
    extra: list[ExcepcionPlan] = []

    def excepcion(codigo: Excepcion, mensaje: str, **donde) -> None:
        extra.append(
            ExcepcionPlan(codigo.value, mensaje, _SUGERENCIAS[codigo], **donde)
        )

    if previas:
        plan = planificar(
            recuento,
            corte=corte,
            corte_motivo=corte_motivo,
            generado_en=generado_en,
            productos=productos,
            exclusiones=exclusiones,
            previas=previas,
            carga_inicial_sin_registrar=0,
            ahora=ahora,
        )
        if plan.conciliacion_aplicada is None:
            excepcion(
                Excepcion.CARGA_INICIAL_NO_ES_PRIMERA,
                "Ya hay conciliaciones registradas: "
                + ", ".join(sorted(p.codigo for p in previas))
                + ".",
            )
            plan.lineas = []
            plan.excepciones = extra
            plan.indicadores = {}
            plan.ausencias = {}
            plan.aplicable = False
            plan.huella = _huella(
                plan, productos, exclusiones, previas, _ingresos(ingresos)
            )
        return plan

    por_producto: dict[str, list[IngresoInicial]] = {}
    for ingreso in ingresos:
        por_producto.setdefault(ingreso.producto_id, []).append(ingreso)
    conocidos = {p.id for p in productos}
    dia = corte.astimezone(zona).date().isoformat()
    referencias = sorted({i.referencia for i in ingresos})
    if not ingresos:
        excepcion(
            Excepcion.SIN_CARGA_INICIAL,
            "No hay ingresos INV-INICIAL sin vincular.",
        )
    if len(referencias) > 1:
        excepcion(
            Excepcion.CARGA_INICIAL_ORIGEN_INVALIDO,
            "La carga inicial tiene que ser un único evento y hay ingresos "
            f"con referencias distintas: {', '.join(referencias)}.",
        )
    for ingreso in sorted(ingresos, key=lambda i: i.movimiento):
        problema = None
        coincide = _REFERENCIA_INICIAL.fullmatch(ingreso.referencia)
        if coincide is None:
            problema = (
                f"la referencia {ingreso.referencia} no tiene el formato"
            )
        elif coincide.group(1) != dia:
            problema = (
                f"la referencia {ingreso.referencia} no es del día del "
                f"recuento ({dia})"
            )
        elif ingreso.lote is not None:
            problema = "tiene lote y la carga inicial es sin lote"
        elif ingreso.producto_id not in conocidos:
            problema = "su producto no está en el universo"
        elif len(por_producto[ingreso.producto_id]) > 1:
            problema = (
                f"{ingreso.producto_id} tiene más de un ingreso de la carga"
            )
        elif ingreso.cantidad <= 0:
            problema = "su cantidad no es positiva"
        if problema:
            excepcion(
                Excepcion.CARGA_INICIAL_ORIGEN_INVALIDO,
                f"El ingreso {ingreso.movimiento}: {problema}.",
                producto=ingreso.producto_id,
            )

    # Los ingresos posteriores al corte salen de M: su fecha efectiva pasa a
    # ser el corte. Los anteriores ya estan en el teorico.
    ajustados = []
    for producto in productos:
        posteriores = sum(
            (
                i.cantidad
                for i in por_producto.get(producto.id, [])
                if i.registrado_en > corte
            ),
            CERO,
        )
        ajustados.append(
            ProductoAlCorte(
                **{
                    **asdict(producto),
                    "posteriores": producto.posteriores - posteriores,
                }
            )
        )
    plan = planificar(
        recuento,
        corte=corte,
        corte_motivo=corte_motivo,
        generado_en=generado_en,
        productos=ajustados,
        exclusiones=exclusiones,
        previas=[],
        carga_inicial_sin_registrar=0,
        ahora=ahora,
    )
    lineas = []
    for linea in plan.lineas:
        propios = por_producto.get(linea.producto_id or "", [])
        vinculados = tuple(sorted(i.movimiento for i in propios))
        if linea.producto_id and linea.diferencia:
            cargado = sum(
                (i.cantidad for i in por_producto.get(linea.producto_id, [])),
                CERO,
            )
            excepcion(
                Excepcion.CARGA_INICIAL_INCONSISTENTE,
                f"{linea.producto_id} ({linea.producto_codigo}): el recuento "
                f"dice {linea.contada} y el stock al corte con la carga "
                f"inicial ({cargado}) es {linea.teorico_al_corte}.",
                producto=linea.producto_id,
                fila=linea.fila_archivo,
                sku=linea.producto_codigo,
            )
        lineas.append(
            LineaPlan(
                **{**asdict(linea), "movimientos_vinculados": vinculados}
            )
            if vinculados
            else linea
        )
    plan.lineas = lineas
    plan.excepciones = plan.excepciones + extra
    plan.indicadores = indicadores(plan.lineas, plan.excepciones)
    plan.aplicable = not plan.excepciones
    plan.huella = _huella(
        plan, ajustados, exclusiones, [], _ingresos(ingresos)
    )
    return plan


def _ingresos(ingresos: list[IngresoInicial]) -> list[dict]:
    return [
        {
            **asdict(i),
            "registrado_en": i.registrado_en.astimezone(timezone.utc),
        }
        for i in sorted(ingresos, key=lambda i: i.movimiento)
    ]


# --- Indicadores (DEC-AJ-64, §9) ---------------------------------------------


def indicadores(
    lineas: list[LineaPlan], excepciones: list[ExcepcionPlan]
) -> dict:
    """Formulas y denominadores explicitos. U: lineas con producto; Z: sin
    existencias (T = 0 y C = 0); U*: relevantes (U sin Z). La exactitud se
    mide sobre U*, asi los ceros en RMA y en el recuento no la inflan."""
    universo = [linea for linea in lineas if linea.producto_id]
    sin_existencias = [
        linea
        for linea in universo
        if not linea.teorico_al_corte and not linea.contada
    ]
    relevantes = [
        linea for linea in universo if linea.teorico_al_corte or linea.contada
    ]
    sin_diferencia = [linea for linea in relevantes if not linea.diferencia]
    positivos = [linea for linea in universo if linea.diferencia > 0]
    negativos = [linea for linea in universo if linea.diferencia < 0]
    unidades_positivas = sum((linea.diferencia for linea in positivos), CERO)
    unidades_negativas = sum((-linea.diferencia for linea in negativos), CERO)
    teorico_total = sum((linea.teorico_al_corte for linea in relevantes), CERO)
    absoluta = unidades_positivas + unidades_negativas
    excluidas = [
        linea for linea in lineas if linea.estado == EstadoLinea.EXCLUIDA
    ]
    con_diferencia = len(positivos) + len(negativos)
    return {
        "version_formulas": VERSION_FORMULAS,
        "productos_conciliados": len(universo),
        "productos_sin_existencias": len(sin_existencias),
        "productos_relevantes": len(relevantes),
        "productos_sin_diferencias": len(sin_diferencia),
        "exactitud_por_producto": _porcentaje(
            len(sin_diferencia), len(relevantes)
        ),
        "exactitud_incluyendo_sin_existencias": _porcentaje(
            len(universo) - con_diferencia, len(universo)
        ),
        "productos_con_diferencias": con_diferencia,
        "porcentaje_con_diferencias": _porcentaje(
            con_diferencia, len(relevantes)
        ),
        "productos_con_ajuste_positivo": len(positivos),
        "productos_con_ajuste_negativo": len(negativos),
        "unidades_ajuste_positivo": unidades_positivas,
        "unidades_ajuste_negativo": unidades_negativas,
        "diferencia_neta": unidades_positivas - unidades_negativas,
        "diferencia_absoluta": absoluta,
        "unidades_teoricas": teorico_total,
        "exactitud_en_unidades": (
            _redondear((1 - absoluta / teorico_total) * CIEN)
            if teorico_total > 0
            else None
        ),
        "excepciones": dict(
            sorted(Counter(e.codigo for e in excepciones).items())
        ),
        "filas_excluidas": len(excluidas),
        "unidades_excluidas": sum(
            (linea.contada for linea in excluidas), CERO
        ),
        "valorizacion": None,  # ABI-58: sin costos confiables
    }


def ausencias(lineas: list[LineaPlan]) -> dict:
    """DEC-AJ-67: lo que produce la regla «ausente cuenta cero»."""
    universo = [linea for linea in lineas if linea.producto_id]
    ausentes = [linea for linea in universo if linea.cero_por_ausencia]
    negativos = [linea for linea in ausentes if linea.diferencia < 0]
    return {
        "productos_ausentes": len(ausentes),
        "ausentes_con_ajuste_negativo": len(negativos),
        "unidades_por_ausencia": sum(
            (-linea.diferencia for linea in negativos), CERO
        ),
        "ausentes_que_quedan_en_cero": sum(
            1 for linea in ausentes if linea.fisico_despues == 0
        ),
        "productos_que_quedan_en_cero": sum(
            1
            for linea in universo
            if linea.diferencia and linea.fisico_despues == 0
        ),
        "ceros_explicitos": sum(
            1 for linea in universo if linea.cero_explicito
        ),
        "ceros_por_ausencia": len(ausentes),
    }


# --- Huella del plan ---------------------------------------------------------


def _huella(plan, productos, exclusiones, previas, extra=None) -> str:
    """Todo lo que, si cambia entre la vista previa y la aplicacion, obliga
    a revisar de nuevo (§10.3): el archivo, el corte y su motivo, cada
    producto (clasificacion, activacion, control, alta, F, R y M), las
    exclusiones, las conciliaciones previas y el plan resultante."""
    contenido = {
        "version": VERSION_FORMULAS,
        "archivo": plan.huella_archivo,
        # QA O-1: el mismo instante con otra zona da la misma huella.
        "corte": plan.corte.astimezone(timezone.utc).isoformat(),
        "motivo": plan.corte_motivo,
        "productos": [
            asdict(p) for p in sorted(productos, key=lambda p: p.id)
        ],
        "exclusiones": [
            asdict(e) for e in sorted(exclusiones, key=lambda e: e.id)
        ],
        "previas": [
            {**asdict(p), "corte": p.corte.astimezone(timezone.utc)}
            for p in sorted(previas, key=lambda p: p.codigo)
        ],
        "lineas": [asdict(linea) for linea in plan.lineas],
        "excepciones": [asdict(e) for e in plan.excepciones],
    }
    if extra is not None:
        contenido["extra"] = extra
    texto = json.dumps(
        contenido, sort_keys=True, default=_serializar, ensure_ascii=False
    )
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


__all__ = [
    "VERSION_FORMULAS",
    "ConciliacionPrevia",
    "EstadoLinea",
    "Excepcion",
    "ExcepcionPlan",
    "ExclusionVigente",
    "IngresoInicial",
    "LineaPlan",
    "PlanConciliacion",
    "ProductoAlCorte",
    "RecuentoInvalidoError",
    "ausencias",
    "ceros",
    "diferencia_porcentual",
    "indicadores",
    "planificar",
    "planificar_carga_inicial",
]
