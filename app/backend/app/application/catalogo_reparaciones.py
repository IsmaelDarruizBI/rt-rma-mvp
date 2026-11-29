"""Catalogo de reparaciones: Tipo -> Variante -> Modelo (DEC-AJ-31 a 33).

- ``vista_catalogo``: Tipos de nivel 1, variantes, Tipos + Variante y
  compatibilidades (tambien las desactivadas), para Configuracion.
- ``guardar_clase_reparacion``: alta o edicion de un Tipo de nivel 1
  (``CR-NNN``), con auditoria.
- ``agregar_variante``: crea la combinacion Tipo + Variante (una fila
  clasificada de ``tipo_reparacion``, ``TR-NNN``) sin precio, puntaje ni
  garantias inventados: precio por modelo sin precios (pendiente), puntaje
  0 y los plazos generales iniciales.
- ``guardar_compatibilidades``: agrega, excluye o vuelve a incluir modelos
  de un Tipo + Variante, con auditoria.
- ``aplicar_carga``: la carga inicial reproducible (vista previa o
  aplicacion todo o nada, idempotente). Crea lo que falta y NO sobrescribe
  lo existente: lo que difiere se informa como advertencia.

Solo PostgreSQL (DC23): en JSON los catalogos son de solo lectura.
"""

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError

from app.domain.models import (
    AlcanceMarca,
    CambioConfiguracion,
    ClaseReparacion,
    CompatibilidadGeneral,
    CompatibilidadReparacion,
    EntidadConfiguracion,
    ModeloEquipo,
    OrigenCompatibilidad,
    TipoReparacion,
    Usuario,
    VarianteReparacion,
)
from app.services import permisos
from app.services.autorizacion import (
    validar_alguno_de,
    validar_cambio_de_catalogo,
)
from app.services.configuracion import clave_precio_modelo, texto
from app.services.equivalencia_modelos import (
    clasificar,
    clave_marca,
    tokens_modelo,
)
from app.services.exceptions import (
    CodigoDuplicadoError,
    EntidadNoEncontradaError,
    PrecondicionInvalidaError,
)

from .codigos import con_reintento_de_codigo
from .configuracion import (
    GARANTIA_CON_CHECKIN_INICIAL,
    GARANTIA_SIN_CHECKIN_INICIAL,
    _repositorio,
    listar_modelos_administrables,
)
from .contexto import ApplicationContext

CAMPOS_CLASE = ("nombre", "descripcion", "activo")
CAMPOS_VARIANTE = ("nombre", "alcance_marca", "posicion", "activo")
CAMPO_COMPATIBLE = "compatible"


def _limpio(valor: str | None) -> str | None:
    return " ".join((valor or "").split()) or None


def _clave(texto_: str | None) -> str:
    return (_limpio(texto_) or "").casefold()


def clave_modelo(marca: str, modelo: str, variante: str | None) -> tuple:
    """DEC-AJ-35: la clave de equivalencia unica (marca y tokens del modelo,
    ``services.equivalencia_modelos``), la misma que impide modelos
    repetidos en Configuracion: «iPhone 15Pro» es «iPhone 15» + «Pro»."""
    return (clave_marca(marca), tokens_modelo(marca, modelo, variante))


def nombre_tipo_variante(clase: str, variante: str) -> str:
    """El nombre de la fila Tipo + Variante: «Cambio de batería · Apple»."""
    return f"{clase} · {variante}"


# --- Lectura -----------------------------------------------------------------


def vista_catalogo(contexto: ApplicationContext) -> dict:
    """Lo que muestra Configuracion › Tipos de reparacion."""
    catalogos = contexto.catalogos
    return {
        "editable": contexto.configuracion is not None,
        "variantes": [
            v.model_dump(mode="json")
            for v in catalogos.listar_variantes_reparacion()
        ],
        "clases": [
            c.model_dump(mode="json")
            for c in catalogos.listar_clases_reparacion()
        ],
        "compatibilidades": [
            c.model_dump(mode="json")
            for c in catalogos.listar_compatibilidades_reparacion()
        ],
    }


# --- Tipos de nivel 1 --------------------------------------------------------


def _cambios(
    entidad: EntidadConfiguracion,
    campos: Sequence[str],
    anterior: BaseModel | None,
    nuevo: BaseModel,
    *,
    usuario: Usuario,
    fecha,
) -> list[CambioConfiguracion]:
    return [
        CambioConfiguracion(
            entidad=entidad,
            clave=nuevo.id,  # type: ignore[attr-defined]
            campo=campo,
            valor_anterior=(
                texto(getattr(anterior, campo)) if anterior else None
            ),
            valor_nuevo=texto(getattr(nuevo, campo)),
            usuario_id=usuario.id,
            fecha=fecha,
        )
        for campo in campos
        if (anterior is None and texto(getattr(nuevo, campo)) is not None)
        or (
            anterior is not None
            and texto(getattr(anterior, campo)) != texto(getattr(nuevo, campo))
        )
    ]


def guardar_clase_reparacion(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    codigo: str | None = None,
    nombre: str,
    descripcion: str | None = None,
    activo: bool = True,
    nuevo: bool,
) -> ClaseReparacion:
    """Alta o edicion de un Tipo de Reparacion de nivel 1, con auditoria.

    Permisos de Tipos de reparacion (crear; editar o desactivar). El nombre
    es unico sin distinguir mayusculas. Desactivarlo deja de ofrecer sus
    variantes sin tocar la vigencia de cada una.
    """
    repositorio = _repositorio(contexto)
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    validar_alguno_de(
        usuario,
        permisos.TIPOS_REPARACION.crear
        if nuevo
        else permisos.alguno(
            permisos.TIPOS_REPARACION.editar,
            permisos.TIPOS_REPARACION.desactivar,
        ),
    )
    codigo_informado = (codigo or "").strip().upper() or None
    if not nuevo and codigo_informado is None:
        raise PrecondicionInvalidaError("Falta el codigo del Tipo a editar.")

    def intento():
        codigo_ = codigo_informado
        with contexto.transaccion():
            existentes = contexto.catalogos.listar_clases_reparacion()
            anterior = None
            if not nuevo:
                anterior = next(
                    (c for c in existentes if c.id == codigo_), None
                )
                if anterior is None:
                    raise EntidadNoEncontradaError(
                        f"No existe el Tipo de Reparacion {codigo_}"
                    )
            elif codigo_ is None:
                codigo_ = repositorio.reservar_codigo("CR")
            elif any(c.id == codigo_ for c in existentes):
                raise CodigoDuplicadoError(
                    f"Ya existe el Tipo de Reparacion {codigo_}."
                )
            try:
                clase = ClaseReparacion(
                    id=codigo_,
                    nombre=_limpio(nombre) or "",
                    descripcion=_limpio(descripcion),
                    activo=activo,
                )
            except ValidationError as error:
                raise PrecondicionInvalidaError(
                    "El Tipo necesita un nombre y un codigo con formato "
                    "CR-001."
                ) from error
            repetido = next(
                (
                    c
                    for c in existentes
                    if c.id != clase.id
                    and _clave(c.nombre) == _clave(clase.nombre)
                ),
                None,
            )
            if repetido is not None:
                raise PrecondicionInvalidaError(
                    f"Ya existe el Tipo {repetido.id} «{repetido.nombre}»."
                )
            validar_cambio_de_catalogo(
                usuario,
                permisos.TIPOS_REPARACION,
                alta=anterior is None,
                cambiados=(
                    campo
                    for campo in CAMPOS_CLASE
                    if anterior is not None
                    and texto(getattr(anterior, campo))
                    != texto(getattr(clase, campo))
                ),
            )
            cambios = _cambios(
                EntidadConfiguracion.CLASE_REPARACION,
                CAMPOS_CLASE,
                anterior,
                clase,
                usuario=usuario,
                fecha=fecha,
            )
            if not cambios:
                raise PrecondicionInvalidaError(
                    f"El Tipo {clase.id} ya tiene esos valores: no hay "
                    "cambios."
                )
            repositorio.guardar_clase_reparacion(
                clase, nuevo=nuevo, cambios=cambios
            )
        return clase

    return con_reintento_de_codigo(
        intento, generado=nuevo and codigo_informado is None
    )


def _tipo_variante_nuevo(
    codigo: str, clase: ClaseReparacion, variante: VarianteReparacion
) -> TipoReparacion:
    """La fila Tipo + Variante, sin valores inventados (DEC-AJ-32): precio
    por modelo sin precios (pendiente hasta que se carguen), puntaje 0
    (sin puntaje) y los plazos generales iniciales de garantia."""
    return TipoReparacion(
        id=codigo,
        nombre=nombre_tipo_variante(clase.nombre, variante.nombre),
        precio=0,
        puntaje=0,
        garantia_dias=GARANTIA_CON_CHECKIN_INICIAL,
        garantia_con_checkin=GARANTIA_CON_CHECKIN_INICIAL,
        garantia_sin_checkin=GARANTIA_SIN_CHECKIN_INICIAL,
        precio_por_modelo=True,
        clase_id=clase.id,
        variante_id=variante.id,
        alcance_marca=variante.alcance_marca,
        modelos_compatibles=(),
        clase_nombre=clase.nombre,
        variante_nombre=variante.nombre,
    )


def _cambios_alta_tipo(
    tipo: TipoReparacion, *, usuario: Usuario, fecha
) -> list[CambioConfiguracion]:
    campos = (
        "nombre",
        "precio_por_modelo",
        "puntaje",
        "garantia_con_checkin",
        "garantia_sin_checkin",
        "clase_id",
        "variante_id",
        "compatibilidad_general",
    )
    return [
        CambioConfiguracion(
            entidad=EntidadConfiguracion.TIPO_REPARACION,
            clave=tipo.id,
            campo=campo,
            valor_nuevo=texto(getattr(tipo, campo)),
            usuario_id=usuario.id,
            fecha=fecha,
        )
        for campo in campos
        # DEC-AJ-47: la compatibilidad general, solo si la tiene.
        if getattr(tipo, campo) is not None
    ]


def agregar_variante(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    clase_id: str,
    variante_id: str,
) -> TipoReparacion:
    """Ofrece el Tipo de nivel 1 en una Variante: crea la fila Tipo +
    Variante (``TR-NNN``). Unica por (Tipo, Variante)."""
    repositorio = _repositorio(contexto)
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    validar_alguno_de(usuario, permisos.TIPOS_REPARACION.crear)

    def intento():
        with contexto.transaccion():
            catalogos = contexto.catalogos
            clase = next(
                (
                    c
                    for c in catalogos.listar_clases_reparacion()
                    if c.id == clase_id
                ),
                None,
            )
            if clase is None:
                raise EntidadNoEncontradaError(
                    f"No existe el Tipo de Reparacion {clase_id}"
                )
            variante = next(
                (
                    v
                    for v in catalogos.listar_variantes_reparacion()
                    if v.id == variante_id
                ),
                None,
            )
            if variante is None:
                raise EntidadNoEncontradaError(
                    f"No existe la variante {variante_id}"
                )
            if not variante.activo:
                raise PrecondicionInvalidaError(
                    f"La variante {variante.nombre} no esta activa."
                )
            existente = next(
                (
                    t
                    for t in catalogos.listar_tipos_reparacion()
                    if t.clase_id == clase.id and t.variante_id == variante.id
                ),
                None,
            )
            if existente is not None:
                raise PrecondicionInvalidaError(
                    f"«{clase.nombre}» ya tiene la variante "
                    f"{variante.nombre} ({existente.id})."
                )
            tipo = _tipo_variante_nuevo(
                repositorio.reservar_codigo("TR"), clase, variante
            )
            repositorio.guardar_tipo_reparacion(
                tipo,
                nuevo=True,
                cambios=_cambios_alta_tipo(tipo, usuario=usuario, fecha=fecha),
            )
        return tipo

    return con_reintento_de_codigo(intento, generado=True)


# --- Compatibilidades --------------------------------------------------------


@dataclass(frozen=True)
class CambioCompatibilidad:
    modelo_equipo_id: str
    activo: bool


def _exigir_marca(
    tipo: TipoReparacion, modelo: ModeloEquipo
) -> None:
    variante = tipo.alcance_marca
    if variante is None:
        return
    apple = modelo.marca.strip().casefold() == "apple"
    if apple != (variante is AlcanceMarca.APPLE):
        alcance = (
            "solo Apple"
            if variante is AlcanceMarca.APPLE
            else "equipos no Apple"
        )
        raise PrecondicionInvalidaError(
            f"{modelo.nombre} no corresponde a la variante de "
            f"«{tipo.nombre}» ({alcance})."
        )


def _cambio_compatible(
    tipo_id: str,
    modelo_id: str,
    anterior: bool | None,
    nuevo: bool,
    *,
    usuario: Usuario,
    fecha,
) -> CambioConfiguracion:
    return CambioConfiguracion(
        entidad=EntidadConfiguracion.COMPATIBILIDAD_REPARACION,
        clave=clave_precio_modelo(tipo_id, modelo_id),
        campo=CAMPO_COMPATIBLE,
        valor_anterior=texto(anterior),
        valor_nuevo=texto(nuevo),
        usuario_id=usuario.id,
        fecha=fecha,
    )


def guardar_compatibilidades(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    tipo_id: str,
    cambios: Sequence[CambioCompatibilidad],
) -> list[CambioConfiguracion]:
    """Incluye o excluye modelos de un Tipo + Variante, todo o nada.

    Solo en Tipos clasificados y con modelos de la marca de su Variante. Un
    modelo excluido queda desactivado (no se borra). Los trabajos ya
    cargados no cambian.
    """
    repositorio = _repositorio(contexto)
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    validar_alguno_de(usuario, permisos.TIPOS_REPARACION.editar)
    if not cambios:
        raise PrecondicionInvalidaError(
            "No hay compatibilidades para guardar."
        )
    if len({c.modelo_equipo_id for c in cambios}) != len(cambios):
        raise PrecondicionInvalidaError("Un modelo aparece dos veces.")
    with contexto.transaccion():
        tipo = contexto.catalogos.obtener_tipo_reparacion(tipo_id)
        if not tipo.clasificado:
            raise PrecondicionInvalidaError(
                f"{tipo.id} no tiene Tipo de nivel 1 ni Variante: se ofrece "
                "para cualquier modelo."
            )
        modelos = {m.id: m for m in listar_modelos_administrables(contexto)}
        actuales = {
            c.modelo_equipo_id: c
            for c in contexto.catalogos.listar_compatibilidades_reparacion()
            if c.tipo_reparacion_id == tipo.id
        }
        filas: list[CompatibilidadReparacion] = []
        auditoria: list[CambioConfiguracion] = []
        for cambio in cambios:
            modelo = modelos.get(cambio.modelo_equipo_id)
            if modelo is None:
                raise EntidadNoEncontradaError(
                    f"No existe el modelo de equipo {cambio.modelo_equipo_id}"
                )
            actual = actuales.get(modelo.id)
            if actual is not None and actual.activo == cambio.activo:
                continue
            if actual is None and not cambio.activo:
                continue
            if cambio.activo:
                _exigir_marca(tipo, modelo)
            filas.append(
                CompatibilidadReparacion(
                    tipo_reparacion_id=tipo.id,
                    modelo_equipo_id=modelo.id,
                    activo=cambio.activo,
                    origen=(
                        actual.origen
                        if actual
                        else OrigenCompatibilidad.MANUAL
                    ),
                )
            )
            auditoria.append(
                _cambio_compatible(
                    tipo.id,
                    modelo.id,
                    actual.activo if actual else None,
                    cambio.activo,
                    usuario=usuario,
                    fecha=fecha,
                )
            )
        if not filas:
            raise PrecondicionInvalidaError(
                "Las compatibilidades ya tienen esos valores: no hay cambios."
            )
        repositorio.guardar_compatibilidades(filas, auditoria)
    return auditoria


# --- Carga inicial (DEC-AJ-33) -----------------------------------------------


class VarianteCarga(BaseModel):
    codigo: str = Field(pattern=r"^[A-Z][A-Z0-9_]*$")
    nombre: str = Field(min_length=1)
    alcance_marca: AlcanceMarca
    posicion: int = Field(default=1, ge=1)


class ClaseCarga(BaseModel):
    codigo: str = Field(pattern=r"^CR-\d{3,}$")
    nombre: str = Field(min_length=1)
    descripcion: str | None = None
    # Codigos de las variantes en las que se ofrece (puede no tener
    # ninguna todavia: queda pendiente del listado de origen).
    variantes: list[str] = Field(default_factory=list)
    # DEC-AJ-47 (ABI-55): variante -> compatibilidad general (solo
    # Multimarca). Hoy, Diagnostico y Limpieza y mantenimiento.
    compatibilidad_general: dict[str, CompatibilidadGeneral] = Field(
        default_factory=dict
    )


class ModeloCarga(BaseModel):
    marca: str = Field(min_length=1)
    modelo: str = Field(min_length=1)
    variante: str | None = None


class CompatibilidadCarga(BaseModel):
    clase: str
    variante: str
    marca: str
    modelo: str
    variante_modelo: str | None = None
    origen: OrigenCompatibilidad


class VinculoCarga(BaseModel):
    """Reutilizar un Tipo de Reparacion existente (sin clasificar) como la
    combinacion Tipo + Variante, en lugar de crear otro (DEC-AJ-38)."""

    clase: str = Field(pattern=r"^CR-\d{3,}$")
    variante: str = Field(min_length=1)
    tipo: str = Field(min_length=1)


class PlanCarga(BaseModel):
    """Lo que el script de carga valido en los archivos (DEC-AJ-33)."""

    huella: str = Field(pattern=r"^[0-9a-f]{64}$")
    variantes: list[VarianteCarga] = Field(default_factory=list)
    clases: list[ClaseCarga] = Field(default_factory=list)
    modelos: list[ModeloCarga] = Field(default_factory=list)
    compatibilidades: list[CompatibilidadCarga] = Field(default_factory=list)
    # DEC-AJ-38: opcional y propio de cada entorno; vacio, como antes.
    vinculos: list[VinculoCarga] = Field(default_factory=list)


@dataclass
class Conteo:
    nuevas: int = 0
    existentes: int = 0
    # Solo en Tipos + Variante: Tipos existentes reutilizados (DEC-AJ-38).
    vinculadas: int = 0

    def json(self) -> dict:
        datos = {"nuevas": self.nuevas, "existentes": self.existentes}
        if self.vinculadas:
            datos["vinculadas"] = self.vinculadas
        return datos


@dataclass
class ResultadoCarga:
    aplicada: bool = False
    carga_id: str | None = None
    variantes: Conteo = field(default_factory=Conteo)
    clases: Conteo = field(default_factory=Conteo)
    tipos_variante: Conteo = field(default_factory=Conteo)
    modelos: Conteo = field(default_factory=Conteo)
    compatibilidades: Conteo = field(default_factory=Conteo)
    # DEC-AJ-47: combinaciones con compatibilidad general (nuevas: las que
    # la reciben en esta carga; existentes: las que ya la tienen).
    compatibilidad_general: Conteo = field(default_factory=Conteo)
    advertencias: list[str] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)
    # DEC-AJ-38: los Tipos existentes que se reutilizan, con lo que
    # conservan (vista previa de los registros afectados).
    vinculos: list[dict] = field(default_factory=list)

    @property
    def hay_cambios(self) -> bool:
        if self.tipos_variante.vinculadas:
            return True
        return any(
            c.nuevas
            for c in (
                self.variantes,
                self.clases,
                self.tipos_variante,
                self.modelos,
                self.compatibilidades,
                self.compatibilidad_general,
            )
        )

    def json(self) -> dict:
        return {
            "aplicada": self.aplicada,
            "carga_id": self.carga_id,
            "variantes": self.variantes.json(),
            "clases": self.clases.json(),
            "tipos_variante": self.tipos_variante.json(),
            "modelos": self.modelos.json(),
            "compatibilidades": self.compatibilidades.json(),
            "compatibilidad_general": self.compatibilidad_general.json(),
            "advertencias": self.advertencias,
            "errores": self.errores,
            "vinculos": self.vinculos,
        }


class CargaConErroresError(PrecondicionInvalidaError):
    codigo = "CARGA_CON_ERRORES"


class VistaPreviaDistintaError(PrecondicionInvalidaError):
    """Lo que se aplicaria ya no es lo que mostro la vista previa
    aprobada (cambio la base o el plan): no se escribe nada."""

    codigo = "VISTA_PREVIA_DISTINTA"


def huella_vista_previa(plan: PlanCarga, resultado: ResultadoCarga) -> str:
    """La huella de una vista previa: el plan (archivos y vinculos) y todo
    lo que la carga haria en la base (conteos, vinculos con lo que
    conservan, advertencias y errores). Dos vistas previas con la misma
    huella aplican exactamente lo mismo."""
    datos = resultado.json()
    datos.pop("aplicada")
    datos.pop("carga_id")
    contenido = json.dumps(
        {"plan": plan.huella, "vista_previa": datos},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(contenido.encode("utf-8")).hexdigest()


def _por_codigo(elementos: Iterable, nombre: str) -> dict:
    return {getattr(e, nombre): e for e in elementos}


def _vinculos_validos(
    plan: PlanCarga,
    tipos: list[TipoReparacion],
    por_combinacion: dict,
    clases: dict,
    variantes: dict,
    resultado: "ResultadoCarga",
) -> dict[tuple[str, str], TipoReparacion]:
    """DEC-AJ-38: los vinculos del plan que se pueden aplicar. Un Tipo se
    reutiliza solo si existe, no esta clasificado, no es «Otros» y no se
    vincula dos veces; la combinacion tiene que estar en el plan y sin un
    Tipo + Variante propio. Lo demas es un error (no se aplica nada)."""
    por_codigo = {t.id: t for t in tipos}
    ofrecidas = {(c.codigo, v) for c in plan.clases for v in c.variantes}
    validos: dict[tuple[str, str], TipoReparacion] = {}
    usados: set[str] = set()
    for v in plan.vinculos:
        texto = f"Vínculo {v.clase}/{v.variante} → {v.tipo}"
        tipo = por_codigo.get(v.tipo)
        combinacion = (v.clase, v.variante)
        if tipo is None:
            resultado.errores.append(f"{texto}: el Tipo no existe.")
        elif v.tipo in usados:
            resultado.errores.append(
                f"{texto}: el Tipo ya se vincula a otra combinación."
            )
        elif combinacion not in ofrecidas:
            resultado.errores.append(
                f"{texto}: la combinación no está en el catálogo."
            )
        elif combinacion in validos:
            resultado.errores.append(
                f"{texto}: la combinación tiene dos vínculos."
            )
        elif tipo.clasificado:
            if (tipo.clase_id, tipo.variante_id) == combinacion:
                continue  # ya vinculado: la combinacion ya existe
            resultado.errores.append(
                f"{texto}: el Tipo ya es {tipo.clase_id}/{tipo.variante_id}."
            )
        elif combinacion in por_combinacion:
            resultado.errores.append(
                f"{texto}: la combinación ya tiene su Tipo "
                f"{por_combinacion[combinacion].id}."
            )
        else:
            validos[combinacion] = tipo
            usados.add(v.tipo)
    return validos


def _vista_del_vinculo(
    contexto: ApplicationContext,
    tipo: TipoReparacion,
    clase: ClaseReparacion,
    variante: VarianteReparacion,
) -> dict:
    """Lo que conserva el Tipo reutilizado y quien lo referencia."""
    catalogos = contexto.catalogos
    relaciones = (
        # Solo se muestran: sin bloquear la fila (la vista previa puede
        # correr en una transaccion READ ONLY).
        contexto.configuracion.relaciones_de_catalogo(
            "tipo_reparacion", tipo.id, bloquear=False
        )
        if contexto.configuracion is not None
        else None
    )
    return {
        "tipo": tipo.id,
        "nombre": tipo.nombre,
        "combinacion": f"{clase.id}/{variante.id}",
        "destino": nombre_tipo_variante(clase.nombre, variante.nombre),
        "precio_por_modelo": tipo.precio_por_modelo,
        "precios_modelo": len(tipo.precios_modelo),
        "puntaje": tipo.puntaje,
        "garantia_con_checkin": tipo.garantia_con_checkin,
        "garantia_sin_checkin": tipo.garantia_sin_checkin,
        "insumos_previstos": sum(
            1
            for i in catalogos.listar_tipo_reparacion_insumos()
            if i.tipo_reparacion_id == tipo.id
        ),
        "requisitos": sum(
            1
            for r in catalogos.listar_tipo_reparacion_requisitos()
            if r.tipo_reparacion_id == tipo.id and r.activo
        ),
        "mesas": sorted(
            e.estacion_id
            for e in catalogos.listar_tipo_reparacion_estaciones()
            if e.tipo_reparacion_id == tipo.id
        ),
        "referencias": dict(relaciones or []),
        "nota": (
            "Conserva su código, nombre, precios, puntaje, garantías, "
            "insumos, Mesas e historial; desde la carga se ofrece solo "
            "para los modelos compatibles de la combinación."
        ),
    }


def aplicar_carga(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    plan: PlanCarga,
    aplicar: bool,
    vista_previa_aprobada: str | None = None,
    ejecucion: dict | None = None,
) -> ResultadoCarga:
    """Vista previa (``aplicar`` falso) o aplicacion de la carga inicial.

    ``vista_previa_aprobada`` (la herramienta de carga en un entorno,
    ``scripts.catalogo_reparaciones cargar-base``): la huella de la vista
    previa que se autorizo. Antes de escribir se recalcula dentro de la
    misma transaccion; si no coincide, ``VistaPreviaDistintaError`` y no se
    escribe nada. ``ejecucion`` (autorizacion, respaldo, entorno) queda en
    el registro inmutable de la carga.

    Compara con la base y crea solo lo que falta: variantes y Tipos por
    codigo, Tipos + Variante por (Tipo, Variante), modelos por (marca,
    modelo, variante) y compatibilidades por (Tipo + Variante, modelo). Lo
    existente no se modifica aunque difiera (se advierte): una
    compatibilidad desactivada a mano no se reactiva. Con errores no
    aplica nada. Sin nada nuevo no registra una carga. Solo
    Administracion (CONFIGURACION_ADMINISTRAR).
    """
    repositorio = _repositorio(contexto)
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_alguno_de(usuario, permisos.CONFIGURACION_ADMINISTRAR)
    fecha = contexto.ahora()
    resultado = ResultadoCarga()
    with contexto.transaccion():
        catalogos = contexto.catalogos
        variantes = _por_codigo(catalogos.listar_variantes_reparacion(), "id")
        clases = _por_codigo(catalogos.listar_clases_reparacion(), "id")
        tipos = catalogos.listar_tipos_reparacion()
        modelos = listar_modelos_administrables(contexto)
        compatibles = {
            (c.tipo_reparacion_id, c.modelo_equipo_id): c
            for c in catalogos.listar_compatibilidades_reparacion()
        }

        # 1. Variantes.
        variantes_nuevas: list[VarianteReparacion] = []
        nombres_variante = {_clave(v.nombre): v.id for v in variantes.values()}
        for v in plan.variantes:
            existente = variantes.get(v.codigo)
            if existente is not None:
                resultado.variantes.existentes += 1
                if (
                    _clave(existente.nombre) != _clave(v.nombre)
                    or existente.alcance_marca is not v.alcance_marca
                ):
                    resultado.advertencias.append(
                        f"La variante {v.codigo} ya existe con otros datos "
                        f"(«{existente.nombre}», "
                        f"{existente.alcance_marca.value}): no se modifica."
                    )
                continue
            otro = nombres_variante.get(_clave(v.nombre))
            if otro is not None:
                resultado.errores.append(
                    f"La variante «{v.nombre}» ya existe con el codigo {otro}."
                )
                continue
            nueva = VarianteReparacion(
                id=v.codigo,
                nombre=_limpio(v.nombre) or v.nombre,
                alcance_marca=v.alcance_marca,
                posicion=v.posicion,
            )
            variantes[nueva.id] = nueva
            nombres_variante[_clave(nueva.nombre)] = nueva.id
            variantes_nuevas.append(nueva)
            resultado.variantes.nuevas += 1

        # 2. Tipos de nivel 1.
        clases_nuevas: list[ClaseReparacion] = []
        nombres_clase = {_clave(c.nombre): c.id for c in clases.values()}
        for c in plan.clases:
            existente = clases.get(c.codigo)
            if existente is not None:
                resultado.clases.existentes += 1
                if _clave(existente.nombre) != _clave(c.nombre):
                    resultado.advertencias.append(
                        f"El Tipo {c.codigo} ya existe como "
                        f"«{existente.nombre}» (el archivo dice "
                        f"«{c.nombre}»): no se modifica."
                    )
                continue
            otro = nombres_clase.get(_clave(c.nombre))
            if otro is not None:
                resultado.errores.append(
                    f"El Tipo «{c.nombre}» ya existe con el codigo {otro}."
                )
                continue
            nueva = ClaseReparacion(
                id=c.codigo,
                nombre=_limpio(c.nombre) or c.nombre,
                descripcion=_limpio(c.descripcion),
            )
            clases[nueva.id] = nueva
            nombres_clase[_clave(nueva.nombre)] = nueva.id
            clases_nuevas.append(nueva)
            resultado.clases.nuevas += 1

        # 3. Tipos + Variante.
        por_combinacion = {
            (t.clase_id, t.variante_id): t for t in tipos if t.clasificado
        }
        combinaciones_nuevas: list[
            tuple[ClaseReparacion, VarianteReparacion]
        ] = []
        # DEC-AJ-38: Tipos existentes a reutilizar, por combinacion.
        a_vincular = _vinculos_validos(
            plan, tipos, por_combinacion, clases, variantes, resultado
        )
        vinculados: list[
            tuple[TipoReparacion, ClaseReparacion, VarianteReparacion]
        ] = []
        # DEC-AJ-47: la compatibilidad general de cada combinacion del plan
        # y las combinaciones existentes que todavia no la tienen.
        generales: dict[tuple[str, str], CompatibilidadGeneral] = {}
        a_completar: list[tuple[tuple[str, str], CompatibilidadGeneral]] = []
        for c in plan.clases:
            clase = clases.get(c.codigo)
            for codigo_variante in c.variantes:
                variante = variantes.get(codigo_variante)
                if clase is None or variante is None:
                    resultado.errores.append(
                        f"{c.codigo} con la variante {codigo_variante}: "
                        "falta el Tipo o la variante."
                    )
                    continue
                general = c.compatibilidad_general.get(codigo_variante)
                if general is not None:
                    if variante.alcance_marca is not AlcanceMarca.OTRAS_MARCAS:
                        resultado.errores.append(
                            f"{c.codigo}/{codigo_variante}: la "
                            "compatibilidad general es solo de una "
                            "variante Multimarca."
                        )
                        continue
                    generales[(clase.id, variante.id)] = general
                if (clase.id, variante.id) in por_combinacion:
                    resultado.tipos_variante.existentes += 1
                    actual = por_combinacion[(clase.id, variante.id)]
                    if general is not None:
                        if actual.compatibilidad_general is general:
                            resultado.compatibilidad_general.existentes += 1
                        elif actual.compatibilidad_general is None:
                            a_completar.append(
                                ((clase.id, variante.id), general)
                            )
                            resultado.compatibilidad_general.nuevas += 1
                    continue
                if general is not None:
                    resultado.compatibilidad_general.nuevas += 1
                existente = a_vincular.get((clase.id, variante.id))
                if existente is not None:
                    if general is not None:
                        a_completar.append(((clase.id, variante.id), general))
                    vinculados.append((existente, clase, variante))
                    resultado.tipos_variante.vinculadas += 1
                    resultado.vinculos.append(
                        _vista_del_vinculo(
                            contexto, existente, clase, variante
                        )
                    )
                    continue
                combinaciones_nuevas.append((clase, variante))
                resultado.tipos_variante.nuevas += 1

        # 4. Modelos. DEC-AJ-35: se reutiliza el equivalente unico; con
        # varios equivalentes o uno ambiguo no se crea nada.
        por_clave: dict[tuple, ModeloEquipo] = {}
        repetidos: dict[tuple, list[ModeloEquipo]] = {}
        for existente in modelos:
            clave = clave_modelo(
                existente.marca, existente.modelo, existente.variante
            )
            repetidos.setdefault(clave, []).append(existente)
            por_clave.setdefault(clave, existente)
        modelos_nuevos: list[ModeloCarga] = []
        claves_nuevas: set[tuple] = set()
        for m in plan.modelos:
            clave = clave_modelo(m.marca, m.modelo, m.variante)
            nombre = " ".join(p for p in (m.marca, m.modelo, m.variante) if p)
            if len(repetidos.get(clave, ())) > 1:
                resultado.errores.append(
                    f"«{nombre}» tiene varios equivalentes en el maestro ("
                    + ", ".join(e.id for e in repetidos[clave])
                    + "): no se elige uno."
                )
                continue
            if clave not in por_clave:
                parecidos = clasificar(m.marca, m.modelo, m.variante, modelos)
                if parecidos.mas_especificos or parecidos.menos_especificos:
                    resultado.errores.append(
                        f"«{nombre}» es ambiguo con "
                        + ", ".join(
                            f"{e.id} «{e.nombre}»"
                            for e in parecidos.mas_especificos
                            + parecidos.menos_especificos
                        )
                        + ": no se crea. Corregir el archivo de modelos."
                    )
                    continue
            if clave in por_clave:
                resultado.modelos.existentes += 1
                inactivo = por_clave[clave]
                if not inactivo.activo:
                    resultado.advertencias.append(
                        f"El modelo {inactivo.id} ({inactivo.nombre}) existe "
                        "pero no esta activo: no se reactiva."
                    )
                continue
            if clave in claves_nuevas:
                continue
            claves_nuevas.add(clave)
            modelos_nuevos.append(m)
            resultado.modelos.nuevas += 1

        # 5. Compatibilidades (con los modelos nuevos aun sin codigo).
        ofrecidas = (
            {(c.id, v.id) for c, v in combinaciones_nuevas}
            | {(c.id, v.id) for _, c, v in vinculados}
            | set(por_combinacion)
        )
        compat_nuevas: list[tuple[tuple, tuple, OrigenCompatibilidad]] = []
        vistas: set[tuple] = set()
        for k in plan.compatibilidades:
            combinacion = (k.clase, k.variante)
            clave = clave_modelo(k.marca, k.modelo, k.variante_modelo)
            equipo = " ".join(
                p for p in (k.marca, k.modelo, k.variante_modelo) if p
            )
            descripcion = f"{k.clase}/{k.variante} con {equipo}"
            if (combinacion, clave) in vistas:
                resultado.advertencias.append(
                    f"{descripcion}: repetida en el plan."
                )
                continue
            vistas.add((combinacion, clave))
            if combinacion not in ofrecidas:
                resultado.errores.append(
                    f"{descripcion}: el Tipo no tiene esa variante."
                )
                continue
            variante = variantes[k.variante]
            if clave not in por_clave and clave not in claves_nuevas:
                resultado.errores.append(
                    f"{descripcion}: el modelo no existe ni esta en el "
                    "archivo de modelos."
                )
                continue
            if not variante.admite_marca(k.marca):
                resultado.errores.append(
                    f"{descripcion}: la variante {variante.nombre} no admite "
                    f"la marca {k.marca}."
                )
                continue
            tipo = por_combinacion.get(combinacion)
            modelo = por_clave.get(clave)
            if tipo is not None and modelo is not None:
                actual = compatibles.get((tipo.id, modelo.id))
                if actual is not None:
                    resultado.compatibilidades.existentes += 1
                    if not actual.activo:
                        resultado.advertencias.append(
                            f"{tipo.id}/{modelo.id} esta desactivada en "
                            "Configuracion: no se reactiva."
                        )
                    continue
            compat_nuevas.append((combinacion, clave, k.origen))
            resultado.compatibilidades.nuevas += 1

        if resultado.errores:
            if aplicar:
                raise CargaConErroresError(
                    f"La carga tiene {len(resultado.errores)} errores; no se "
                    f"aplico nada. Primero: {resultado.errores[0]}"
                )
            return resultado
        if aplicar and vista_previa_aprobada is not None:
            calculada = huella_vista_previa(plan, resultado)
            if calculada != vista_previa_aprobada:
                raise VistaPreviaDistintaError(
                    "La carga ya no es la de la vista previa aprobada "
                    f"(huella {calculada[:12]}…, aprobada "
                    f"{vista_previa_aprobada[:12]}…): cambio la base o el "
                    "plan. No se aplico nada; repetir la vista previa."
                )
        if not aplicar or not resultado.hay_cambios:
            return resultado

        # Aplicacion: todo en esta transaccion.
        for variante in variantes_nuevas:
            repositorio.guardar_variante_reparacion(
                variante,
                nuevo=True,
                cambios=_cambios(
                    EntidadConfiguracion.VARIANTE_REPARACION,
                    CAMPOS_VARIANTE,
                    None,
                    variante,
                    usuario=usuario,
                    fecha=fecha,
                ),
            )
        for clase in clases_nuevas:
            repositorio.guardar_clase_reparacion(
                clase,
                nuevo=True,
                cambios=_cambios(
                    EntidadConfiguracion.CLASE_REPARACION,
                    CAMPOS_CLASE,
                    None,
                    clase,
                    usuario=usuario,
                    fecha=fecha,
                ),
            )
        for existente, clase, variante in vinculados:
            repositorio.clasificar_tipo_reparacion(
                existente.id,
                clase_id=clase.id,
                variante_id=variante.id,
                cambios=[
                    CambioConfiguracion(
                        entidad=EntidadConfiguracion.TIPO_REPARACION,
                        clave=existente.id,
                        campo=campo,
                        valor_nuevo=valor,
                        usuario_id=usuario.id,
                        fecha=fecha,
                    )
                    for campo, valor in (
                        ("clase_id", clase.id),
                        ("variante_id", variante.id),
                    )
                ],
            )
            por_combinacion[(clase.id, variante.id)] = existente
        for clase, variante in combinaciones_nuevas:
            tipo = _tipo_variante_nuevo(
                repositorio.reservar_codigo("TR"), clase, variante
            ).model_copy(
                update={
                    "compatibilidad_general": generales.get(
                        (clase.id, variante.id)
                    )
                }
            )
            repositorio.guardar_tipo_reparacion(
                tipo,
                nuevo=True,
                cambios=_cambios_alta_tipo(tipo, usuario=usuario, fecha=fecha),
            )
            por_combinacion[(clase.id, variante.id)] = tipo
        # DEC-AJ-47: una combinacion existente (o recien vinculada) sin su
        # compatibilidad general la recibe; nada mas del Tipo cambia.
        for combinacion, general in a_completar:
            actual = por_combinacion[combinacion]
            repositorio.guardar_tipo_reparacion(
                actual.model_copy(update={"compatibilidad_general": general}),
                nuevo=False,
                cambios=[
                    CambioConfiguracion(
                        entidad=EntidadConfiguracion.TIPO_REPARACION,
                        clave=actual.id,
                        campo="compatibilidad_general",
                        valor_nuevo=general.value,
                        usuario_id=usuario.id,
                        fecha=fecha,
                    )
                ],
            )
        for m in modelos_nuevos:
            modelo = ModeloEquipo(
                id=repositorio.reservar_codigo("MOD"),
                marca=_limpio(m.marca) or m.marca,
                modelo=_limpio(m.modelo) or m.modelo,
                variante=_limpio(m.variante),
            )
            repositorio.guardar_modelo_equipo(
                modelo,
                nuevo=True,
                cambios=[
                    CambioConfiguracion(
                        entidad=EntidadConfiguracion.MODELO_EQUIPO,
                        clave=modelo.id,
                        campo=campo,
                        valor_nuevo=texto(getattr(modelo, campo)),
                        usuario_id=usuario.id,
                        fecha=fecha,
                    )
                    for campo in ("marca", "modelo", "variante", "activo")
                    if getattr(modelo, campo) is not None
                ],
            )
            clave = clave_modelo(modelo.marca, modelo.modelo, modelo.variante)
            por_clave[clave] = modelo
        filas = []
        auditoria = []
        for combinacion, clave, origen in compat_nuevas:
            tipo = por_combinacion[combinacion]
            modelo = por_clave[clave]
            filas.append(
                CompatibilidadReparacion(
                    tipo_reparacion_id=tipo.id,
                    modelo_equipo_id=modelo.id,
                    activo=True,
                    origen=origen,
                )
            )
            auditoria.append(
                _cambio_compatible(
                    tipo.id,
                    modelo.id,
                    None,
                    True,
                    usuario=usuario,
                    fecha=fecha,
                )
            )
        repositorio.guardar_compatibilidades(filas, auditoria)
        resultado.aplicada = True
        resultado.carga_id = str(uuid4())
        repositorio.registrar_carga_catalogo(
            carga_id=resultado.carga_id,
            usuario_id=usuario.id,
            fecha=fecha,
            huella=plan.huella,
            resumen=json.dumps(
                resultado.json()
                | ({"ejecucion": ejecucion} if ejecucion else {}),
                ensure_ascii=False,
            ),
        )
    return resultado
