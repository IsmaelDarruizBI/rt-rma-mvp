"""Trabajo tecnico de la Orden: Detalle, toma de Orden y Ejecucion.

Relacion conceptual:

    OrdenReparacion -> TomaOrden -> EjecucionReparacion -> ReparacionDetail
"""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from .catalogos import TIPO_REPARACION_OTROS
from .enums import (
    CanalComunicacion,
    CausaEleccionPieza,
    CondicionReparacionDetail,
    EstadoControl,
    EstadoEjecucion,
    EstadoReparacionDetail,
    EstadoTomaOrden,
    OrigenAutorizacion,
    OrigenCancelacion,
    OrigenDiagnostico,
    OrigenPrecio,
    PoliticaGarantiaRma,
    ResultadoAutorizacion,
    ResultadoControl,
    ResultadoEvaluacionTecnica,
)
from .inventario import InsumoUtilizado


class EvaluacionTecnica(BaseModel):
    """Una evaluacion tecnica de un Detalle (PROC-REP-183, BR-REP-035).

    Sobre la definicion vigente (``version_definicion``), con el tecnico,
    la fecha/hora, el resultado principal y las observaciones (obligatorias
    en DESCARTADO y REQUIERE_REDEFINICION). Append-only: una redefinicion
    deja la anterior en el historial y no la reemplaza.
    """

    version_definicion: int = Field(ge=1)
    resultado: ResultadoEvaluacionTecnica
    usuario_id: str
    fecha: datetime
    observaciones: str | None = None


class RegistroControlTecnico(BaseModel):
    """Un control tecnico de un Detalle, tal como ocurrio (E14).

    Append-only: aprobar o rechazar agrega un registro y nunca reemplaza
    uno anterior. ``ejecucion_id`` es la Ejecucion cuyo resultado se
    controlo, asi una aprobacion tras un retrabajo queda distinguida del
    rechazo de la Ejecucion previa.
    """

    resultado: ResultadoControl
    usuario_id: str
    fecha: datetime
    observaciones: str | None = None
    ejecucion_id: str | None = None


class RegistroCancelacion(BaseModel):
    """Quien cancelo un Detalle, cuando y por que (PROC-REP-300/305).

    ``origen`` distingue una cancelacion interna del rechazo del cliente;
    default ``INTERNA``: un JSON anterior solo pudo cancelar asi.
    """

    usuario_id: str
    fecha: datetime
    motivo: str
    origen: OrigenCancelacion = OrigenCancelacion.INTERNA


class SolicitudDesistimiento(BaseModel):
    """El cliente pide desistir de un trabajo ya autorizado (DC07).

    La solicitud y la cancelacion efectiva se registran por separado, cada
    una con su usuario y su fecha/hora (BR-REP-014). Si el Detalle esta
    EN_PROGRESO la solicitud no cancela nada: el tecnico interrumpe la
    Ejecucion y recien entonces se cancela (VAR-REP-042). Se conserva
    despues de la cancelacion, como parte de la historia del Detalle.
    """

    usuario_id: str
    fecha: datetime
    motivo: str
    canal: CanalComunicacion


class RegistroAutorizacionCliente(BaseModel):
    """Una decision del cliente sobre un Detalle (PROC-REP-046, BR-REP-028).

    Append-only: una decision nunca se reemplaza. Vale para la definicion
    del Detalle que regia al registrarse (``version_definicion``): una
    redefinicion (PROC-REP-127) abre una version nueva y la decision
    anterior deja de estar vigente, sin borrarse. "Sin respuesta" no se
    registra.

    VAL-15 (DEC-AJ-23): ``origen`` dice como se registro. Una decision
    registrada por Recepcion lleva el canal; la autorizacion de un trabajo
    que agrego Recepcion no tiene canal (no hubo una respuesta aparte).
    """

    version_definicion: int = Field(ge=1)
    resultado: ResultadoAutorizacion
    usuario_id: str
    fecha: datetime
    canal: CanalComunicacion | None = None
    observaciones: str | None = None
    origen: OrigenAutorizacion = OrigenAutorizacion.DECISION_REGISTRADA

    @model_validator(mode="after")
    def _canal_segun_origen(self) -> "RegistroAutorizacionCliente":
        registrada = self.origen is OrigenAutorizacion.DECISION_REGISTRADA
        if registrada and self.canal is None:
            raise ValueError("Una decision registrada lleva el canal.")
        if not registrada and (
            self.canal is not None
            or self.resultado is not ResultadoAutorizacion.AUTORIZADO
        ):
            raise ValueError(
                "La autorizacion de un trabajo de Recepcion es AUTORIZADO y "
                "no tiene canal."
            )
        return self


class DefinicionAnteriorDetalle(BaseModel):
    """Definicion de un Detalle reemplazada por PROC-REP-127 (BR-REP-015).

    Append-only: cada redefinicion agrega la definicion que deja de estar
    vigente (Tipo y snapshots), cuando y quien la reemplazo. La primera
    definicion (PROC-REP-070/075) no genera entrada: solo existe historia
    cuando algo se reemplaza.
    """

    tipo_reparacion_id: str
    precio: Decimal = Field(ge=0)
    puntaje: int = Field(ge=0)
    garantia_dias: int = Field(ge=0)
    reemplazada_en: datetime
    usuario_id: str
    # DEC-AJ-12: la copia de esa definicion (ver ``ReparacionDetail``).
    nombre_trabajo: str | None = None
    modelo_equipo_id: str | None = None
    origen_precio: OrigenPrecio | None = None
    precio_motivo: str | None = None
    precio_definido_por: str | None = None
    precio_definido_en: datetime | None = None
    solo_precio: bool = False


class AjusteGarantia(BaseModel):
    """Cambio manual del plazo de garantia de un Detalle (append-only)."""

    dias_anteriores: int = Field(ge=0)
    dias_nuevos: int = Field(ge=0)
    motivo: str
    usuario_id: str
    fecha: datetime


class EleccionPieza(BaseModel):
    """La pieza concreta elegida para un requisito del Tipo (DEC-AJ-14).

    Append-only: elegir, sustituir o anular agrega un registro que
    ``reemplaza_a`` al anterior del mismo requisito; nunca se modifica uno
    guardado. La eleccion vigente de un requisito es la ultima; con
    ``insumo_id`` ``None`` (anulada por un cambio de modelo o una
    redefinicion) el requisito vuelve a estar pendiente de elegir.

    ``categoria_id`` y ``cantidad`` son la copia del requisito al elegir:
    una vez elegida, el Detalle trabaja con su eleccion aunque el Tipo
    cambie despues. ``modelo_equipo_id`` es el modelo del equipo con el que
    se eligio. ``compatibilidad_no_verificada``: el equipo no tenia modelo
    tecnico y no habia piezas universales, asi que se eligio otra pieza de
    la categoria con motivo (punto 2 de la resolucion de 11.1).

    DEC-AJ-86 (REQ006): ``adicional`` es la clave de un repuesto agregado al
    trabajo fuera de la parametrizacion del Tipo (sin ``requisito_id``):
    nace con causa ``ADICIONAL`` y se quita con ``QUITADA``. Su cadena de
    reemplazos es la de su clave. ``fuera_de_compatibilidad``: la pieza no
    figura como compatible con el modelo del equipo y se eligio igual, con
    motivo.
    """

    id: str
    requisito_id: str | None = None
    adicional: str | None = None
    tipo_reparacion_id: str
    # Vacia solo en un adicional cuyo repuesto no tiene categoria.
    categoria_id: str | None
    cantidad: Decimal = Field(gt=0)
    insumo_id: str | None = None
    causa: CausaEleccionPieza
    compatibilidad_no_verificada: bool = False
    fuera_de_compatibilidad: bool = False
    modelo_equipo_id: str | None = None
    motivo: str | None = None
    usuario_id: str
    fecha: datetime
    reemplaza_a: str | None = None

    @property
    def clave(self) -> str:
        """El requisito o la clave del adicional: su cadena de reemplazos."""
        return self.requisito_id or f"ADICIONAL:{self.adicional}"

    @property
    def es_adicional(self) -> bool:
        return self.adicional is not None


class ReparacionDetail(BaseModel):
    """Trabajo tecnico requerido dentro de una Orden.

    ``precio``, ``puntaje`` y ``garantia_dias`` son snapshots tomados del
    TipoReparacion al crear el Detalle: no se releen del catalogo, para
    que un cambio de precio futuro no altere ordenes ya registradas. Por
    eso solo se guarda ``tipo_reparacion_id``, nunca el objeto.

    ``estado`` y ``condicion`` son dos dimensiones independientes: el
    avance tecnico del trabajo y si algo lo bloquea. ``condicion`` tiene
    default ``SIN_BLOQUEO`` para que un JSON persistido antes de Slice 0
    -que no conoce el campo- siga cargando sin tocarse.
    """

    id: str
    tipo_reparacion_id: str
    # Solo en una reparacion "Otros" (TIPO_REPARACION_OTROS): que se
    # repara, cargado por Recepcion junto con su precio manual.
    descripcion: str | None = None

    precio: Decimal = Field(ge=0)
    puntaje: int = Field(ge=0)
    # Plazo DEFINITIVO de garantia del Detalle (el que va al documento).
    garantia_dias: int = Field(ge=0)
    # Plazo SUGERIDO al definirlo (por el check-in del ingreso, o el del
    # catalogo si no hay check-in). ``None`` en un JSON anterior: el
    # sugerido fue el mismo ``garantia_dias``.
    garantia_dias_sugerida: int | None = Field(default=None, ge=0)
    # DEC-MI-01: copia de la politica de garantia del Tipo al definirlo
    # (BR-REP-015). ``None`` en un Detalle anterior: 90/30 y sin politica.
    garantia_con_checkin: int | None = Field(default=None, ge=0)
    garantia_sin_checkin: int | None = Field(default=None, ge=0)
    politica_garantia_rma: PoliticaGarantiaRma | None = None
    # Cambios manuales del plazo, del mas antiguo al mas reciente.
    ajustes_garantia: list[AjusteGarantia] = Field(default_factory=list)

    estado: EstadoReparacionDetail = EstadoReparacionDetail.DEFINIDO
    condicion: CondicionReparacionDetail = (
        CondicionReparacionDetail.SIN_BLOQUEO
    )

    # Control vigente (el ciclo actual). Un rechazo lo vuelve a PENDIENTE
    # y lo deja sin usuario/fecha hasta el control del retrabajo.
    control_estado: EstadoControl = EstadoControl.PENDIENTE
    control_usuario_id: str | None = None
    control_fecha: datetime | None = None
    control_observaciones: str | None = None

    # E14: todos los controles registrados, del mas antiguo al mas
    # reciente. Default vacio: un JSON anterior sigue cargando.
    controles: list[RegistroControlTecnico] = Field(default_factory=list)

    # BR-REP-026/035: quien diagnostico la definicion vigente y sus
    # evaluaciones tecnicas. Sin origen: Detalle anterior, que no exige
    # evaluacion (los datos existentes no se bloquean).
    origen_diagnostico: OrigenDiagnostico | None = None
    evaluaciones: list[EvaluacionTecnica] = Field(default_factory=list)

    # PROC-REP-300/305: solo en un Detalle CANCELADO.
    cancelacion: RegistroCancelacion | None = None

    # REQ023 (DEC-AJ-99, T-02): el trabajo se realizo y no se registro en su
    # momento; lo registro la edicion administrativa indicada, sin Ejecucion.
    # ``None`` en todos los demas.
    registrado_por_correccion: str | None = None

    # DC07: solicitud de desistimiento del cliente, aparte de la
    # cancelacion efectiva. Pendiente mientras el Detalle no se cancela.
    solicitud_desistimiento: SolicitudDesistimiento | None = None

    observaciones: str | None = None

    # BR-REP-019: en un Detalle de garantia RMA, el Detalle de la Orden
    # origen que motiva el reproceso (solo el ID, no el objeto).
    detalle_origen_id: str | None = None

    # BR-REP-015 / PROC-REP-127: definiciones reemplazadas, de la mas
    # antigua a la mas reciente. Default vacio: un JSON anterior al
    # Slice 9 sigue cargando sin migracion.
    definiciones_anteriores: list[DefinicionAnteriorDetalle] = Field(
        default_factory=list
    )

    # BR-REP-028: decisiones del cliente, de la mas antigua a la mas
    # reciente. Default vacio: un JSON anterior sigue cargando, y en
    # CLIENTE_EXTERNO queda pendiente de autorizacion (no se presume).
    autorizaciones: list[RegistroAutorizacionCliente] = Field(
        default_factory=list
    )

    # DEC-AJ-12 (D-12.2, D-12.4): copia de la definicion vigente. El nombre
    # del Tipo y el modelo del equipo con el que se determino el precio; de
    # donde salio el precio (``OrigenPrecio``), el motivo de un precio manual
    # y quien y cuando lo definio. ``solo_precio``: esta definicion solo
    # definio el precio de la anterior (pendiente definido, tomado del
    # catalogo o cambio de modelo), asi que su evaluacion tecnica sigue
    # valiendo. Vacios en un Detalle anterior: se lee el nombre del catalogo.
    nombre_trabajo: str | None = None
    modelo_equipo_id: str | None = None
    origen_precio: OrigenPrecio | None = None
    precio_motivo: str | None = None
    precio_definido_por: str | None = None
    precio_definido_en: datetime | None = None
    solo_precio: bool = False

    # DEC-AJ-14 (D-14.4): elecciones de la pieza concreta de cada requisito
    # del Tipo, de la mas antigua a la mas reciente (append-only). Vacio en
    # un Detalle anterior o de un Tipo sin requisitos: funciona como antes.
    piezas: list[EleccionPieza] = Field(default_factory=list)

    @property
    def es_otros(self) -> bool:
        """Reparacion no tipificada ("Otros"), con precio manual."""
        return self.tipo_reparacion_id == TIPO_REPARACION_OTROS

    @property
    def precio_pendiente(self) -> bool:
        """DEC-AJ-12: falta definir el precio (``precio`` vale 0 y no es
        un precio)."""
        return self.origen_precio is OrigenPrecio.PENDIENTE

    @property
    def version_definicion(self) -> int:
        """Version de la definicion vigente: 1 + las reemplazadas (127).

        Derivada de ``definiciones_anteriores`` (BR-REP-015): no se
        persiste, asi que un JSON anterior obtiene su version sin
        migracion.
        """
        return len(self.definiciones_anteriores) + 1


class TomaOrden(BaseModel):
    """Participacion activa de un tecnico sobre la Orden completa.

    Distinta de la Ejecucion de un Detalle: una toma puede abarcar varias
    Ejecuciones. Al cerrarse se registra ``fin`` y el estado pasa a
    CERRADA, de modo que una Orden entregada no conserva tomas activas.
    """

    id: str
    usuario_id: str
    estacion_id: str
    estado: EstadoTomaOrden = EstadoTomaOrden.ACTIVA
    inicio: datetime
    fin: datetime | None = None
    # Liberacion por OTRO tecnico (o Coordinacion): quien la libero y por
    # que. ``None`` si la libero su titular o si cerro por el flujo.
    liberada_por: str | None = None
    motivo_liberacion: str | None = None


class EjecucionReparacion(BaseModel):
    """Ejecucion concreta de un Detalle dentro de una toma de Orden.

    ``insumos_utilizados`` es lo efectivamente consumido, confirmado por
    el tecnico en PROC-REP-200. Es la fuente de verdad que PROC-REP-210
    compara contra las reservas para generar consumos y liberaciones.
    """

    id: str
    reparacion_detail_id: str
    toma_orden_id: str
    usuario_id: str
    estado: EstadoEjecucion = EstadoEjecucion.EN_PROGRESO
    inicio: datetime
    fin: datetime | None = None
    insumos_utilizados: list[InsumoUtilizado] = Field(default_factory=list)
    observaciones: str | None = None
    # PROC-REP-200 "Interrumpido" (VAR-REP-003): motivo obligatorio por el
    # que el tecnico dejo el trabajo a medias. ``None`` en las Ejecuciones
    # interrumpidas antes de exigirlo.
    motivo_interrupcion: str | None = None
    # PROC-REP-200 "Requiere redefinicion" (EXC-REP-004): motivo
    # obligatorio por el que la definicion del Detalle dejo de servir.
    motivo_redefinicion: str | None = None
    # DC07B / BR-REP-004: al interrumpir para resolver un desistimiento, el
    # tecnico registra en que estado queda el trabajo y si puede
    # revertirse (las opciones de reversibilidad siguen pendientes de
    # definicion: por ahora si/no). Los materiales son
    # ``insumos_utilizados``. ``None`` en las demas interrupciones.
    estado_trabajo: str | None = None
    reversible: bool | None = None
