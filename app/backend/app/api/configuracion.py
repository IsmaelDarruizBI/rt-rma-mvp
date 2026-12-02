"""Administracion de catalogos con auditoria (DC23, DC23AUD, BR-REP-040).

    GET  /api/admin/catalog          Tipos y Mesas, con sus habilitados
    POST /api/admin/repair-types     alta de un Tipo
    PUT  /api/admin/repair-types/{codigo}            edicion o baja
    PUT  /api/admin/repair-types/{codigo}/model-prices
                                     precios por modelo de un Tipo
    GET  /api/admin/repair-types/supplies
                                     insumos necesarios de los Tipos
                                     (DEC-AJ-14)
    PUT  /api/admin/repair-types/{codigo}/supplies
                                     previstos concretos y requisitos
    GET  /api/admin/device-models    modelos de equipo, activos o no
    POST /api/admin/device-models    alta de un modelo (MOD-NNNN)
    PUT  /api/admin/device-models/{codigo}           edicion o baja
    PUT  /api/admin/stations/{codigo}/repair-types   habilitados de la Mesa
    GET  /api/admin/repair-catalog            Tipos de nivel 1, variantes y
                                              compatibilidades (DEC-AJ-31)
    POST /api/admin/repair-classes            alta de un Tipo de nivel 1
    PUT  /api/admin/repair-classes/{codigo}   edicion o baja
    POST /api/admin/repair-classes/{codigo}/variants
                                              Tipo + Variante (TR-NNN)
    PUT  /api/admin/repair-types/{codigo}/compatible-models
                                              modelos compatibles (DEC-AJ-32)
    POST /api/admin/repair-catalog/load/preview
    POST /api/admin/repair-catalog/load       carga inicial (DEC-AJ-33)
    GET  /api/admin/model-equivalences        equivalencias producto ->
                                              modelo tecnico (DEC-AJ-36)
    GET  /api/admin/model-equivalences/{clave}/history
    PUT  /api/admin/model-equivalences/{clave}       aprobar o descartar
    POST /api/admin/model-equivalences/propose       volver a proponer
    GET  /api/admin/config-changes?entidad=&clave=   auditoria y precios
    GET  /api/admin/users                     usuarios, sus roles y su acceso
                                              (DC27A, VAL-37)
    PUT  /api/admin/users/{codigo}/roles      roles de un usuario
    (alta, datos y contrasenas de los usuarios: ``usuarios.py``)
    GET  /api/admin/permissions               permisos, predeterminados y hoy
    PUT  /api/admin/permissions/{codigo}      roles de un permiso (DC08)
    GET  /api/admin/payment-methods           medios de pago y su recargo
    PUT  /api/admin/payment-methods/{codigo}  recargo de un medio (UX-08)
    GET  /api/admin/company                   datos de la empresa (DEC-AJ-09)
    PUT  /api/admin/company                   edicion, con auditoria
    GET  /api/admin/terms                     versiones de los terminos
    POST /api/admin/terms                     publica una version nueva
    GET  /api/admin/supply-classification     categorias, fabricantes y
                                              modelos (DEC-AJ-14)
    POST /api/admin/supply-categories         alta de una categoria o
                                              subcategoria (CAT-NNN)
    PUT  /api/admin/supply-categories/{codigo}       edicion o baja
    POST /api/admin/supply-manufacturers      alta de un fabricante (FAB-NNN)
    PUT  /api/admin/supply-manufacturers/{codigo}    edicion o baja

Solo Administracion (con sesion real, 403 para los demas roles; el caso de
uso lo valida igual). Las escrituras exigen PostgreSQL (DC23).
"""

from decimal import Decimal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.application.catalogo_reparaciones import (
    CambioCompatibilidad,
    PlanCarga,
    agregar_variante,
    aplicar_carga,
    guardar_clase_reparacion,
    guardar_compatibilidades,
    vista_catalogo,
)
from app.application.catalogos_administrables import (
    catalogo as catalogo_administrable,
)
from app.application.catalogos_administrables import (
    eliminar_de_catalogo,
    guardar_mesa,
    relaciones_de_catalogo,
)
from app.application.checklist import catalogo as catalogo_checklist
from app.application.checklist import (
    guardar_pregunta,
    sincronizar_tipos_equipo,
)
from app.application.clasificacion_insumos import (
    clasificacion_insumos,
    guardar_categoria_insumo,
    guardar_fabricante_repuesto,
)
from app.application.comprobantes import (
    datos_empresa,
    guardar_datos_empresa,
    publicar_terminos,
    versiones_terminos,
)
from app.application.configuracion import (
    CONSERVAR,
    guardar_insumos_necesarios,
    guardar_modelo_equipo,
    guardar_precios_modelo,
    guardar_tipo_reparacion,
    habilitar_tipos_en_mesa,
    historial_de_cambios,
    listar_modelos_administrables,
)
from app.application.equivalencias_modelo import (
    decidir_equivalencia,
    historial_equivalencia,
    listar_equivalencias,
    proponer_equivalencias,
)
from app.application.operativa import (
    MANTENER,
    guardar_insumo,
    guardar_motivo,
    guardar_parametro,
    guardar_recargo_medio_pago,
    listar_motivos,
    parametros,
)
from app.application.productos import guardar_producto, listar_productos
from app.application.roles import (
    VistaPermiso,
    asignar_roles,
    configurar_permiso,
    listar_permisos,
    listar_usuarios_con_roles,
)
from app.domain.models import (
    CambioConfiguracion,
    ClaseProducto,
    ContenidoTextoLegal,
    DatosEmpresa,
    EntidadConfiguracion,
    ModeloEquipo,
    PoliticaGarantiaRma,
    PrecioTipoModelo,
    RolUsuario,
    TextoLegal,
)
from app.domain.models.configuracion import RelacionCatalogo
from app.domain.models.lotes import ControlInsumo
from app.domain.models.operativa import MotivoOperativo, TipoMotivo
from app.services import permisos

from .dependencias import ContextoDep
from .schemas import MedioPagoOut, UsuarioAccesoOut
from .seguridad import exigir_rol, verificar_permiso

router = APIRouter(prefix="/api/admin", tags=["administracion"])

# CFG-03: cada catalogo con su permiso (configurable); lo sensible sigue
# siendo de Administracion (no configurable). VAL-11 (DEC-AJ-22): por
# operacion; la ruta exige la de la operacion y el servicio, la de cada
# campo que cambia (editar los datos, desactivar la vigencia).
_T = permisos.TIPOS_REPARACION
_M = permisos.MESAS
_MOD = permisos.MODELOS_EQUIPO
_I = permisos.INSUMOS
_CAT = permisos.CATEGORIAS_INSUMO
_MAR = permisos.MARCAS
_tipos_ver = [exigir_rol(_T.consultar)]
_tipos_alta = [exigir_rol(_T.crear)]
_tipos_edicion = [exigir_rol(_T.editar, _T.desactivar)]
_tipos_insumos = [exigir_rol(_T.editar)]
_catalogo = [exigir_rol(_T.consultar, _M.consultar)]
_mesas_alta = [exigir_rol(_M.crear)]
_mesas_edicion = [exigir_rol(_M.editar, _M.desactivar)]
_mesas_tipos = [exigir_rol(_M.editar)]
# DEC-AJ-12: precios por modelo y modelos de equipo. La lista de modelos la
# necesitan los dos (la grilla de precios muestra todos los modelos).
_precios = [exigir_rol(permisos.PRECIOS_GESTIONAR)]
_modelos_alta = [exigir_rol(_MOD.crear)]
_modelos_edicion = [exigir_rol(_MOD.editar, _MOD.desactivar)]
_lista_modelos = [exigir_rol(_MOD.consultar, permisos.PRECIOS_GESTIONAR)]
_motivos = [exigir_rol(permisos.MOTIVO_GESTIONAR)]
_insumos_ver = [exigir_rol(_I.consultar)]
_insumos_alta = [exigir_rol(_I.crear)]
_insumos_edicion = [exigir_rol(_I.editar, _I.desactivar)]
# El formulario de insumos usa las categorias y las Marcas.
_clasificacion_ver = [exigir_rol(_I.consultar, _CAT.consultar, _MAR.consultar)]
_categorias_alta = [exigir_rol(_CAT.crear)]
_categorias_edicion = [exigir_rol(_CAT.editar, _CAT.desactivar)]
_marcas_alta = [exigir_rol(_MAR.crear)]
_marcas_edicion = [exigir_rol(_MAR.editar, _MAR.desactivar)]
_checklist = [exigir_rol(permisos.CHECKLIST_GESTIONAR)]
_roles = [exigir_rol(permisos.ROLES_ADMINISTRAR)]
_sistema = [exigir_rol(permisos.CONFIGURACION_ADMINISTRAR)]

# La auditoria de una entidad la ve quien la administra (VAL-11: edita,
# desactiva o elimina; crear sola no alcanza); la completa, Administracion.
PERMISO_DE_ENTIDAD = {
    EntidadConfiguracion.TIPO_REPARACION: _T.gestion,
    EntidadConfiguracion.MESA_TRABAJO: _M.gestion,
    EntidadConfiguracion.MODELO_EQUIPO: _MOD.gestion,
    EntidadConfiguracion.CLASE_REPARACION: _T.gestion,
    EntidadConfiguracion.VARIANTE_REPARACION: _T.gestion,
    EntidadConfiguracion.COMPATIBILIDAD_REPARACION: _T.gestion,
    EntidadConfiguracion.EQUIVALENCIA_MODELO: _MOD.gestion,
    # Las exclusiones de la conciliacion: quien concilia (DEC-AJ-68).
    EntidadConfiguracion.INVENTARIO_EXCLUSION: (
        permisos.INVENTARIO_CONCILIAR,
    ),
    EntidadConfiguracion.PRECIO_MODELO: (permisos.PRECIOS_GESTIONAR,),
    EntidadConfiguracion.MOTIVO: (permisos.MOTIVO_GESTIONAR,),
    EntidadConfiguracion.INSUMO: _I.gestion,
    EntidadConfiguracion.CATEGORIA_INSUMO: _CAT.gestion,
    EntidadConfiguracion.FABRICANTE_REPUESTO: _MAR.gestion,
    EntidadConfiguracion.PLANTILLA: (permisos.PLANTILLA_GESTIONAR,),
    EntidadConfiguracion.CHECKLIST: (permisos.CHECKLIST_GESTIONAR,),
    EntidadConfiguracion.PROVEEDOR: permisos.PROVEEDORES.gestion,
    EntidadConfiguracion.USUARIO: (permisos.ROLES_ADMINISTRAR,),
    EntidadConfiguracion.PERMISO: (permisos.ROLES_ADMINISTRAR,),
}


class TipoReparacionIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    nombre: str = Field(min_length=1)
    precio: Decimal = Field(ge=0)
    puntaje: int = Field(ge=0)
    activo: bool = True
    # DEC-MI-01: plazos segun el check-in y politica RMA (ABI-38).
    # CFG-06 (DF-1, DF-2): todos opcionales. El que no viene se conserva en
    # la edicion; en el alta, el plazo generico toma el de con check-in.
    garantia_dias: int | None = Field(default=None, ge=0)
    garantia_con_checkin: int | None = Field(default=None, ge=0)
    garantia_sin_checkin: int | None = Field(default=None, ge=0)
    politica_garantia_rma: PoliticaGarantiaRma | None = None
    # DEC-AJ-12: si no viene se conserva (en el alta, precio unico).
    precio_por_modelo: bool | None = None


GARANTIAS = (
    "garantia_dias",
    "garantia_con_checkin",
    "garantia_sin_checkin",
    "politica_garantia_rma",
)


def _datos_de_tipo(cuerpo: TipoReparacionIn) -> dict:
    """Los campos de garantia que no vinieron se conservan (CFG-06). Un
    plazo en null tampoco cambia nada; la politica en null es «sin
    definir», como antes."""
    datos = cuerpo.model_dump()
    for campo in GARANTIAS:
        informado = campo in cuerpo.model_fields_set
        if not informado or (
            datos[campo] is None and campo != "politica_garantia_rma"
        ):
            datos[campo] = CONSERVAR
    if datos["precio_por_modelo"] is None:
        datos["precio_por_modelo"] = CONSERVAR
    return datos


class AltaTipoReparacionIn(TipoReparacionIn):
    # CFG-01: opcional. Sin codigo lo genera la base (TR-NNN); el que
    # informa un cliente anterior o un script se respeta.
    codigo: str | None = None


class TiposDeMesaIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    tipos: list[str]


class RolesIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    roles: list[RolUsuario]


@router.get("/catalog", dependencies=_catalogo)
def get_catalogo(contexto: ContextoDep) -> dict:
    catalogos = contexto.catalogos
    habilitados: dict[str, list[str]] = {}
    for compatible in catalogos.listar_tipo_reparacion_estaciones():
        habilitados.setdefault(compatible.estacion_id, []).append(
            compatible.tipo_reparacion_id
        )
    return {
        "editable": contexto.configuracion is not None,
        "tipos": [
            t.model_dump(mode="json")
            for t in catalogos.listar_tipos_reparacion()
        ],
        "mesas": [
            {
                **m.model_dump(mode="json"),
                "tipos": sorted(habilitados.get(m.id, [])),
            }
            for m in catalogos.listar_estaciones()
        ],
    }


@router.post("/repair-types", dependencies=_tipos_alta)
def post_tipo(cuerpo: AltaTipoReparacionIn, contexto: ContextoDep) -> dict:
    tipo = guardar_tipo_reparacion(
        contexto, **_datos_de_tipo(cuerpo), nuevo=True
    )
    return tipo.model_dump(mode="json")


@router.put("/repair-types/{codigo}", dependencies=_tipos_edicion)
def put_tipo(
    codigo: str, cuerpo: TipoReparacionIn, contexto: ContextoDep
) -> dict:
    tipo = guardar_tipo_reparacion(
        contexto, codigo=codigo, **_datos_de_tipo(cuerpo), nuevo=False
    )
    return tipo.model_dump(mode="json")


class PrecioModeloIn(BaseModel):
    modelo_equipo_id: str = Field(min_length=1)
    # ``None``: retira el precio del modelo (queda sin precio de catalogo).
    precio: Decimal | None = Field(default=None, ge=0, decimal_places=2)


class PreciosModeloIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    precios: list[PrecioModeloIn] = Field(min_length=1)


@router.put("/repair-types/{codigo}/model-prices", dependencies=_precios)
def put_precios_modelo(
    codigo: str, cuerpo: PreciosModeloIn, contexto: ContextoDep
) -> dict:
    """DEC-AJ-12: fija o retira precios del Tipo por modelo, con auditoria
    (entidad PRECIO_MODELO), todo o nada. Devuelve el Tipo y los cambios."""
    cambios = guardar_precios_modelo(
        contexto,
        usuario_id=cuerpo.usuario_id,
        precios=[
            PrecioTipoModelo(
                tipo_reparacion_id=codigo,
                modelo_equipo_id=precio.modelo_equipo_id,
                precio=precio.precio,
            )
            for precio in cuerpo.precios
        ],
    )
    tipo = contexto.catalogos.obtener_tipo_reparacion(codigo)
    return {
        "tipo": tipo.model_dump(mode="json"),
        "cambios": [c.model_dump(mode="json") for c in cambios],
    }


# --- Catalogo de reparaciones (DEC-AJ-31 a 33) -------------------------------


class ClaseReparacionIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    nombre: str = Field(min_length=1, max_length=200)
    descripcion: str | None = Field(default=None, max_length=1000)
    activo: bool = True


class VarianteDeClaseIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    variante_id: str = Field(min_length=1)


class CompatibilidadIn(BaseModel):
    modelo_equipo_id: str = Field(min_length=1)
    activo: bool


class CompatibilidadesIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    cambios: list[CompatibilidadIn] = Field(min_length=1, max_length=2000)


class CargaCatalogoIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    plan: PlanCarga


@router.get("/repair-catalog", dependencies=_tipos_ver)
def get_catalogo_reparaciones(contexto: ContextoDep) -> dict:
    """Tipos de nivel 1, variantes y compatibilidades (tambien las
    desactivadas). Los Tipos + Variante vienen en ``/catalog``."""
    return vista_catalogo(contexto)


@router.post("/repair-classes", dependencies=_tipos_alta)
def post_clase(cuerpo: ClaseReparacionIn, contexto: ContextoDep) -> dict:
    clase = guardar_clase_reparacion(
        contexto, **cuerpo.model_dump(), nuevo=True
    )
    return clase.model_dump(mode="json")


@router.put("/repair-classes/{codigo}", dependencies=_tipos_edicion)
def put_clase(
    codigo: str, cuerpo: ClaseReparacionIn, contexto: ContextoDep
) -> dict:
    clase = guardar_clase_reparacion(
        contexto, codigo=codigo, **cuerpo.model_dump(), nuevo=False
    )
    return clase.model_dump(mode="json")


@router.post("/repair-classes/{codigo}/variants", dependencies=_tipos_alta)
def post_variante_de_clase(
    codigo: str, cuerpo: VarianteDeClaseIn, contexto: ContextoDep
) -> dict:
    """Ofrece el Tipo en una Variante: crea el Tipo + Variante (TR-NNN)
    con el precio pendiente y sin modelos compatibles."""
    tipo = agregar_variante(
        contexto,
        usuario_id=cuerpo.usuario_id,
        clase_id=codigo,
        variante_id=cuerpo.variante_id,
    )
    return contexto.catalogos.obtener_tipo_reparacion(tipo.id).model_dump(
        mode="json"
    )


@router.put(
    "/repair-types/{codigo}/compatible-models", dependencies=_tipos_insumos
)
def put_compatibilidades(
    codigo: str, cuerpo: CompatibilidadesIn, contexto: ContextoDep
) -> dict:
    """DEC-AJ-32: incluye o excluye modelos del Tipo + Variante, todo o
    nada y con auditoria. Devuelve el Tipo y los cambios."""
    cambios = guardar_compatibilidades(
        contexto,
        usuario_id=cuerpo.usuario_id,
        tipo_id=codigo,
        cambios=[
            CambioCompatibilidad(c.modelo_equipo_id, c.activo)
            for c in cuerpo.cambios
        ],
    )
    return {
        "tipo": contexto.catalogos.obtener_tipo_reparacion(codigo).model_dump(
            mode="json"
        ),
        "cambios": [c.model_dump(mode="json") for c in cambios],
    }


@router.post("/repair-catalog/load/preview", dependencies=_sistema)
def post_vista_previa_carga(
    cuerpo: CargaCatalogoIn, contexto: ContextoDep
) -> dict:
    """DEC-AJ-33: que crearia la carga inicial, sin escribir nada."""
    return aplicar_carga(
        contexto, usuario_id=cuerpo.usuario_id, plan=cuerpo.plan, aplicar=False
    ).json()


@router.post("/repair-catalog/load", dependencies=_sistema)
def post_carga(cuerpo: CargaCatalogoIn, contexto: ContextoDep) -> dict:
    """DEC-AJ-33: aplica la carga inicial, todo o nada e idempotente."""
    return aplicar_carga(
        contexto, usuario_id=cuerpo.usuario_id, plan=cuerpo.plan, aplicar=True
    ).json()


# --- Equivalencias de modelos (DEC-AJ-36) ----------------------------------

_equivalencias_ver = [exigir_rol(_MOD.consultar)]
_equivalencias_edicion = [exigir_rol(_MOD.editar)]


class DecisionEquivalenciaIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    accion: str = Field(pattern=r"^(APROBAR|DESCARTAR)$")
    modelo_equipo_id: str | None = None
    motivo: str | None = Field(default=None, max_length=1000)


class PropuestaEquivalenciasIn(BaseModel):
    usuario_id: str = Field(min_length=1)


@router.get("/model-equivalences", dependencies=_equivalencias_ver)
def get_equivalencias(contexto: ContextoDep) -> dict:
    """Las equivalencias vigentes de los productos de Ventas con el
    catalogo maestro, con su modelo, candidatos y estado."""
    return listar_equivalencias(contexto)


@router.get(
    "/model-equivalences/{clave}/history", dependencies=_equivalencias_ver
)
def get_historial_equivalencia(clave: str, contexto: ContextoDep) -> list:
    return [
        e.model_dump(mode="json")
        for e in historial_equivalencia(contexto, clave)
    ]


@router.put("/model-equivalences/{clave}", dependencies=_equivalencias_edicion)
def put_equivalencia(
    clave: str, cuerpo: DecisionEquivalenciaIn, contexto: ContextoDep
) -> dict:
    """Aprueba (o corrige) con un modelo o descarta; una version nueva."""
    return decidir_equivalencia(
        contexto,
        usuario_id=cuerpo.usuario_id,
        clave_origen=clave,
        accion=cuerpo.accion,
        modelo_equipo_id=cuerpo.modelo_equipo_id,
        motivo=cuerpo.motivo,
    ).model_dump(mode="json")


@router.post(
    "/model-equivalences/propose", dependencies=_equivalencias_edicion
)
def post_proponer_equivalencias(
    cuerpo: PropuestaEquivalenciasIn, contexto: ContextoDep
) -> dict:
    """Vuelve a proponer las automaticas (por ejemplo, despues de dar de
    alta un modelo); las decisiones manuales no cambian."""
    return proponer_equivalencias(
        contexto, usuario_id=cuerpo.usuario_id
    ).json()


class PrevistoIn(BaseModel):
    insumo_id: str = Field(min_length=1)
    cantidad: Decimal = Field(gt=0)


class RequisitoIn(BaseModel):
    categoria_id: str = Field(min_length=1)
    cantidad: Decimal = Field(gt=0)


class InsumosNecesariosIn(BaseModel):
    """DEC-AJ-14: el conjunto completo; lo que no viene se quita (un
    requisito se desactiva, nunca se borra)."""

    usuario_id: str = Field(min_length=1)
    insumos: list[PrevistoIn] = Field(default_factory=list)
    requisitos: list[RequisitoIn] = Field(default_factory=list)


def _insumos_necesarios(contexto: ContextoDep) -> dict:
    catalogos = contexto.catalogos
    return {
        "previstos": [
            p.model_dump(mode="json")
            for p in catalogos.listar_tipo_reparacion_insumos()
        ],
        "requisitos": [
            r.model_dump(mode="json")
            for r in catalogos.listar_tipo_reparacion_requisitos()
        ],
    }


@router.get("/repair-types/supplies", dependencies=_tipos_ver)
def get_insumos_necesarios(contexto: ContextoDep) -> dict:
    """DEC-AJ-14: los insumos previstos concretos y los requisitos por
    categoria de todos los Tipos, con los insumos y las categorias para
    elegirlos (activos o no: un Tipo puede conservar uno dado de baja)."""
    with contexto.lectura():
        necesarios = _insumos_necesarios(contexto)
        insumos = contexto.catalogos.listar_insumos()
        categorias = contexto.operativa.listar_categorias_insumo()
    return {
        "editable": contexto.configuracion is not None,
        **necesarios,
        "insumos": [
            {
                "id": i.id,
                "codigo": i.codigo,
                "nombre": i.nombre,
                "unidad": i.unidad,
                "activo": i.activo,
                "categoria_id": i.categoria_id,
                "fabricante_id": i.fabricante_id,
                "variante": i.variante,
                "codigo_fabricante": i.codigo_fabricante,
                "modelos_compatibles": list(i.modelos_compatibles),
            }
            for i in insumos
        ],
        "categorias": [c.model_dump(mode="json") for c in categorias],
    }


@router.put("/repair-types/{codigo}/supplies", dependencies=_tipos_insumos)
def put_insumos_necesarios(
    codigo: str, cuerpo: InsumosNecesariosIn, contexto: ContextoDep
) -> dict:
    """DEC-AJ-14: insumos necesarios de un Tipo (previstos concretos y
    requisitos por categoria), en bloque y con auditoria (entidad
    TIPO_REPARACION, campos insumos_previstos y requisitos)."""
    cambios = guardar_insumos_necesarios(
        contexto,
        usuario_id=cuerpo.usuario_id,
        tipo_reparacion_id=codigo,
        previstos=[(p.insumo_id, p.cantidad) for p in cuerpo.insumos],
        requisitos=[(r.categoria_id, r.cantidad) for r in cuerpo.requisitos],
    )
    with contexto.lectura():
        necesarios = _insumos_necesarios(contexto)
    return {
        "tipo_reparacion_id": codigo,
        "previstos": [
            p
            for p in necesarios["previstos"]
            if p["tipo_reparacion_id"] == codigo
        ],
        "requisitos": [
            r
            for r in necesarios["requisitos"]
            if r["tipo_reparacion_id"] == codigo
        ],
        "cambios": [c.model_dump(mode="json") for c in cambios],
    }


class ModeloEquipoIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    marca: str = Field(min_length=1)
    modelo: str = Field(min_length=1)
    variante: str | None = None
    numeros_modelo: list[str] = Field(default_factory=list)
    activo: bool = True


class AltaModeloEquipoIn(ModeloEquipoIn):
    # Opcional: sin codigo lo genera la base (MOD-NNNN).
    codigo: str | None = None


def _modelo_out(modelo: ModeloEquipo) -> dict:
    return {**modelo.model_dump(mode="json"), "nombre": modelo.nombre}


@router.get("/device-models", dependencies=_lista_modelos)
def get_modelos_admin(contexto: ContextoDep) -> dict:
    """DEC-AJ-12 (D-12.5): todos los modelos, activos o no."""
    return {
        "editable": contexto.configuracion is not None,
        "modelos": [
            _modelo_out(m) for m in listar_modelos_administrables(contexto)
        ],
    }


@router.post("/device-models", dependencies=_modelos_alta)
def post_modelo(cuerpo: AltaModeloEquipoIn, contexto: ContextoDep) -> dict:
    return _modelo_out(
        guardar_modelo_equipo(contexto, **cuerpo.model_dump(), nuevo=True)
    )


@router.put("/device-models/{codigo}", dependencies=_modelos_edicion)
def put_modelo(
    codigo: str, cuerpo: ModeloEquipoIn, contexto: ContextoDep
) -> dict:
    return _modelo_out(
        guardar_modelo_equipo(
            contexto, codigo=codigo, **cuerpo.model_dump(), nuevo=False
        )
    )


class MesaIn(BaseModel):
    """VAL-11: alta (sin codigo: el siguiente EST) o edicion de una Mesa."""

    usuario_id: str = Field(min_length=1)
    codigo: str | None = None
    nombre: str = Field(min_length=1)
    activa: bool = True


@router.post("/stations", dependencies=_mesas_alta)
def post_mesa(cuerpo: MesaIn, contexto: ContextoDep) -> dict:
    mesa = guardar_mesa(
        contexto,
        usuario_id=cuerpo.usuario_id,
        codigo=cuerpo.codigo,
        nombre=cuerpo.nombre,
        activa=cuerpo.activa,
        nuevo=True,
    )
    return mesa.model_dump(mode="json")


@router.put("/stations/{codigo}", dependencies=_mesas_edicion)
def put_mesa(codigo: str, cuerpo: MesaIn, contexto: ContextoDep) -> dict:
    mesa = guardar_mesa(
        contexto,
        usuario_id=cuerpo.usuario_id,
        codigo=codigo,
        nombre=cuerpo.nombre,
        activa=cuerpo.activa,
        nuevo=False,
    )
    return mesa.model_dump(mode="json")


class EliminacionIn(BaseModel):
    usuario_id: str = Field(min_length=1)


@router.get("/catalog-items/{segmento}/{codigo}/relations")
def get_relaciones_catalogo(
    segmento: str, codigo: str, request: Request, contexto: ContextoDep
) -> list[RelacionCatalogo]:
    """VAL-11: lo que impide eliminar la fila (vacio: se puede). Lo ve
    quien la consulta o la puede eliminar."""
    propio = catalogo_administrable(segmento)
    verificar_permiso(
        request,
        contexto,
        propio.permisos.consultar,
        propio.permisos.eliminar,
    )
    return relaciones_de_catalogo(contexto, segmento=segmento, codigo=codigo)


@router.delete("/catalog-items/{segmento}/{codigo}")
def delete_de_catalogo(
    segmento: str,
    codigo: str,
    usuario_id: str,
    request: Request,
    contexto: ContextoDep,
) -> dict:
    """VAL-11: elimina la fila solo sin relaciones ni historial (409
    CATALOGO_CON_RELACIONES si tiene: se desactiva). Exige eliminar del
    catalogo."""
    propio = catalogo_administrable(segmento)
    verificar_permiso(request, contexto, propio.permisos.eliminar)
    eliminar_de_catalogo(
        contexto, segmento=segmento, codigo=codigo, usuario_id=usuario_id
    )
    return {"eliminado": codigo}


@router.put("/stations/{codigo}/repair-types", dependencies=_mesas_tipos)
def put_tipos_de_mesa(
    codigo: str, cuerpo: TiposDeMesaIn, contexto: ContextoDep
) -> CambioConfiguracion:
    return habilitar_tipos_en_mesa(
        contexto,
        usuario_id=cuerpo.usuario_id,
        estacion_id=codigo,
        tipo_ids=cuerpo.tipos,
    )


@router.get("/config-changes")
def get_cambios(
    request: Request,
    contexto: ContextoDep,
    entidad: EntidadConfiguracion | None = None,
    clave: str | None = None,
) -> list[CambioConfiguracion]:
    """La auditoria: la de una entidad, para quien la administra (CFG-03);
    la completa (o la de parametros y recargos), solo Administracion."""
    verificar_permiso(
        request,
        contexto,
        permisos.CONFIGURACION_ADMINISTRAR,
        *PERMISO_DE_ENTIDAD.get(entidad, ()),
    )
    return historial_de_cambios(contexto, entidad=entidad, clave=clave)


@router.get("/users", dependencies=_roles)
def get_usuarios_y_roles(contexto: ContextoDep) -> list[UsuarioAccesoOut]:
    """VAL-37: con el estado de su acceso (sin contrasenas ni hashes)."""
    return [
        UsuarioAccesoOut.desde_dominio(u)
        for u in listar_usuarios_con_roles(contexto)
    ]


@router.put("/users/{codigo}/roles", dependencies=_roles)
def put_roles_de_usuario(
    codigo: str, cuerpo: RolesIn, contexto: ContextoDep
) -> UsuarioAccesoOut:
    return UsuarioAccesoOut.desde_dominio(
        asignar_roles(
            contexto,
            usuario_id=cuerpo.usuario_id,
            destino_id=codigo,
            roles=cuerpo.roles,
        )
    )


@router.get("/permissions", dependencies=_roles)
def get_permisos(contexto: ContextoDep) -> list[VistaPermiso]:
    return listar_permisos(contexto)


@router.put("/permissions/{codigo}", dependencies=_roles)
def put_permiso(
    codigo: str, cuerpo: RolesIn, contexto: ContextoDep
) -> VistaPermiso:
    return configurar_permiso(
        contexto,
        usuario_id=cuerpo.usuario_id,
        codigo=codigo,
        roles=cuerpo.roles,
    )


class MotivoIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    tipo: TipoMotivo
    nombre: str = Field(min_length=1)
    activo: bool = True
    requiere_descripcion: bool = False


class AltaMotivoIn(MotivoIn):
    # CFG-01: opcional; sin codigo lo genera la base (CANC-NNN o INT-NNN).
    codigo: str | None = None


class ParametroIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    valor: str = Field(min_length=1)


@router.get("/reasons", dependencies=_motivos)
def get_motivos_admin(contexto: ContextoDep) -> dict:
    return {
        "editable": contexto.operativa.editable,
        "motivos": listar_motivos(contexto),
    }


@router.post("/reasons", dependencies=_motivos)
def post_motivo(
    cuerpo: AltaMotivoIn, contexto: ContextoDep
) -> MotivoOperativo:
    return guardar_motivo(contexto, **cuerpo.model_dump(), nuevo=True)


@router.put("/reasons/{codigo}", dependencies=_motivos)
def put_motivo(
    codigo: str, cuerpo: MotivoIn, contexto: ContextoDep
) -> MotivoOperativo:
    return guardar_motivo(
        contexto, codigo=codigo, **cuerpo.model_dump(), nuevo=False
    )


@router.get("/parameters", dependencies=_sistema)
def get_parametros(contexto: ContextoDep) -> dict:
    return {
        "editable": contexto.operativa.editable,
        "parametros": parametros(contexto),
    }


@router.put("/parameters/{clave}", dependencies=_sistema)
def put_parametro(
    clave: str, cuerpo: ParametroIn, contexto: ContextoDep
) -> dict[str, str]:
    return guardar_parametro(
        contexto, usuario_id=cuerpo.usuario_id, clave=clave, valor=cuerpo.valor
    )


class RecargoMedioPagoIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    recargo_porcentaje: Decimal = Field(ge=0, le=100)


@router.get("/payment-methods", dependencies=_sistema)
def get_medios_pago_admin(contexto: ContextoDep) -> dict:
    """UX-08: los medios de pago con su recargo, para Administracion."""
    return {
        "editable": contexto.operativa.editable,
        "medios": [
            MedioPagoOut.desde_dominio(m).model_dump(mode="json")
            for m in contexto.catalogos.listar_medios_pago()
        ],
    }


@router.put("/payment-methods/{codigo}", dependencies=_sistema)
def put_recargo_medio_pago(
    codigo: str, cuerpo: RecargoMedioPagoIn, contexto: ContextoDep
) -> MedioPagoOut:
    return MedioPagoOut.desde_dominio(
        guardar_recargo_medio_pago(
            contexto,
            usuario_id=cuerpo.usuario_id,
            medio_id=codigo,
            porcentaje=cuerpo.recargo_porcentaje,
        )
    )


class DatosEmpresaIn(BaseModel):
    """DEC-AJ-09: lo que edita «Datos de la empresa». Un campo vacio queda
    sin informar; el nombre comercial es obligatorio."""

    usuario_id: str = Field(min_length=1)
    nombre: str = Field(min_length=1)
    razon_social: str | None = None
    cuit: str | None = None
    direccion: str | None = None
    telefono: str | None = None
    email: str | None = None
    horario: str | None = None
    pie_comprobante: str | None = None


@router.get("/company", dependencies=_sistema)
def get_datos_empresa(contexto: ContextoDep) -> dict:
    return {
        "editable": contexto.operativa.editable,
        "empresa": datos_empresa(contexto).model_dump(mode="json"),
    }


@router.put("/company", dependencies=_sistema)
def put_datos_empresa(
    cuerpo: DatosEmpresaIn, contexto: ContextoDep
) -> DatosEmpresa:
    datos = cuerpo.model_dump(exclude={"usuario_id"})
    return guardar_datos_empresa(
        contexto, usuario_id=cuerpo.usuario_id, datos=datos
    )


class TerminosIn(BaseModel):
    """DEC-AJ-09: una version nueva y completa de los terminos y
    condiciones. Los apartados se numeran en el orden recibido."""

    usuario_id: str = Field(min_length=1)
    titulo: str = Field(min_length=1)
    contenido: ContenidoTextoLegal


@router.get("/terms", dependencies=_sistema)
def get_terminos(contexto: ContextoDep) -> dict:
    """Las versiones publicadas (de la primera a la ultima) y la vigente."""
    vista = versiones_terminos(contexto)
    return {
        "editable": contexto.operativa.editable,
        "tipo": vista.tipo.value,
        "vigente": (
            vista.vigente.model_dump(mode="json") if vista.vigente else None
        ),
        "versiones": [v.model_dump(mode="json") for v in vista.versiones],
    }


@router.post("/terms", dependencies=_sistema)
def post_terminos(cuerpo: TerminosIn, contexto: ContextoDep) -> TextoLegal:
    return publicar_terminos(
        contexto,
        usuario_id=cuerpo.usuario_id,
        titulo=cuerpo.titulo,
        contenido=cuerpo.contenido,
    )


class InsumoIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    # CFG-01 (D4): opcional. En el alta, sin codigo se usa el identificador;
    # en la edicion no cambia (si se informa, debe ser el mismo).
    codigo: str | None = None
    nombre: str = Field(min_length=1)
    unidad: str | None = None
    activo: bool = True
    # DEC-MI-10 y DEC-MI-09: control por lote o serie y precio.
    control: ControlInsumo | None = None
    precio: Decimal | None = Field(default=None, ge=0)
    # DEC-AJ-11: opcional; null lo quita. En la edicion, si no se informa,
    # se conserva el actual.
    stock_minimo: Decimal | None = Field(default=None, ge=0)
    # DEC-AJ-14: clasificacion (codigos CAT y FAB) y modelos compatibles
    # (codigos MOD; lista vacia: universal). En la edicion, el que no se
    # informa se conserva; null (o la lista vacia) lo quita.
    categoria_id: str | None = None
    fabricante_id: str | None = None
    variante: str | None = None
    codigo_fabricante: str | None = None
    modelos_compatibles: list[str] | None = None
    # DEC-AJ-51: la Clase (en el alta, sin informar: REPUESTO; en la
    # edicion, sin informar se conserva). La Categoria tiene que ser de esa
    # Clase y es obligatoria, como en Productos.
    clase: ClaseProducto | None = None

    def pedido(self, campo: str):
        """El valor informado, o ``MANTENER`` si el pedido no lo trae."""
        if campo in self.model_fields_set:
            valor = getattr(self, campo)
            if campo == "modelos_compatibles":
                return valor or []
            return valor
        return MANTENER

    def stock_minimo_pedido(self):
        return self.pedido("stock_minimo")

    def clasificacion_pedida(self) -> dict:
        return {
            campo: self.pedido(campo)
            for campo in (
                "categoria_id",
                "fabricante_id",
                "variante",
                "codigo_fabricante",
                "modelos_compatibles",
            )
        } | {"clase": self.clase if self.clase is not None else MANTENER}


class AltaInsumoIn(InsumoIn):
    # CFG-01 (D4): opcional; sin identificador lo genera la base (INS-NNN).
    clave: str | None = None


@router.get("/supplies", dependencies=_insumos_ver)
def get_insumos_admin(contexto: ContextoDep) -> dict:
    return {
        "editable": contexto.operativa.editable,
        "insumos": [
            i.model_dump(mode="json")
            for i in contexto.catalogos.listar_insumos()
        ],
    }


@router.post("/supplies", dependencies=_insumos_alta)
def post_insumo(cuerpo: AltaInsumoIn, contexto: ContextoDep) -> dict:
    return guardar_insumo(
        contexto,
        usuario_id=cuerpo.usuario_id,
        clave=cuerpo.clave,
        codigo=cuerpo.codigo,
        nombre=cuerpo.nombre,
        unidad=cuerpo.unidad,
        activo=cuerpo.activo,
        nuevo=True,
        control=cuerpo.control,
        precio=cuerpo.precio,
        stock_minimo=cuerpo.stock_minimo,
        **cuerpo.clasificacion_pedida(),
        # Las mismas reglas que Productos (DEC-AJ-51).
        exigir_categoria=True,
    ).model_dump(mode="json")


@router.put("/supplies/{clave}", dependencies=_insumos_edicion)
def put_insumo(clave: str, cuerpo: InsumoIn, contexto: ContextoDep) -> dict:
    return guardar_insumo(
        contexto,
        usuario_id=cuerpo.usuario_id,
        clave=clave,
        codigo=cuerpo.codigo,
        nombre=cuerpo.nombre,
        unidad=cuerpo.unidad,
        activo=cuerpo.activo,
        nuevo=False,
        control=cuerpo.control,
        precio=cuerpo.precio,
        stock_minimo=cuerpo.stock_minimo_pedido(),
        **cuerpo.clasificacion_pedida(),
        exigir_categoria=True,
        permitir_heredado_sin_categoria=True,
    ).model_dump(mode="json")


# --- Productos (catalogo v2, DEC-AJ-51 a 54) ---------------------------------


class ProductoIn(BaseModel):
    """Alta o edicion completa desde Configuracion → Productos.

    Clase y Categoria (de esa Clase) obligatorias. La marca del equipo y
    los modelos compatibles (aprobados o pendientes) son solo de los
    Repuestos. El precio, el control por lote, el stock minimo y el codigo
    no se editan aca: se conservan."""

    usuario_id: str = Field(min_length=1)
    nombre: str = Field(min_length=1)
    clase: ClaseProducto
    categoria_id: str | None = None
    fabricante_id: str | None = None
    caracteristicas: str | None = None
    unidad: str | None = None
    marca_equipo: str | None = None
    modelos_compatibles: list[str] = Field(default_factory=list)
    modelos_pendientes: list[str] = Field(default_factory=list)
    activo: bool = True
    # Opcionales: sin informar se conservan. El precio exige
    # PRECIOS_GESTIONAR; ``null`` lo quita.
    control: ControlInsumo | None = None
    precio: Decimal | None = Field(default=None, ge=0)
    stock_minimo: Decimal | None = Field(default=None, ge=0)


class AltaProductoIn(ProductoIn):
    # Opcional, como en insumos: sin identificador lo genera la base.
    clave: str | None = None


def _producto_out(guardado) -> dict:
    return {
        "producto": guardado.producto.model_dump(mode="json"),
        "ordenes_revisadas": guardado.ordenes_revisadas,
        "tipos_actualizados": guardado.tipos_actualizados,
    }


def _datos_producto(cuerpo: ProductoIn) -> dict:
    return {
        "usuario_id": cuerpo.usuario_id,
        "nombre": cuerpo.nombre,
        "clase": cuerpo.clase,
        "categoria_id": cuerpo.categoria_id,
        "fabricante_id": cuerpo.fabricante_id,
        "caracteristicas": cuerpo.caracteristicas,
        "unidad": cuerpo.unidad,
        "marca_equipo": cuerpo.marca_equipo,
        "modelos_compatibles": cuerpo.modelos_compatibles,
        "modelos_pendientes": cuerpo.modelos_pendientes,
        "activo": cuerpo.activo,
        "control": cuerpo.control,
        **{
            campo: getattr(cuerpo, campo)
            for campo in ("precio", "stock_minimo")
            if campo in cuerpo.model_fields_set
        },
    }


@router.get("/products", dependencies=_insumos_ver)
def get_productos(
    contexto: ContextoDep,
    clase: ClaseProducto | None = None,
    categoria: str | None = None,
    fabricante: str | None = None,
    marca_equipo: str | None = None,
    modelo: str | None = None,
    q: str | None = None,
    activos: bool | None = None,
) -> dict:
    """La tabla de Productos, con sus filtros (Clase, Categoria, Marca
    fabricante, marca del equipo, Modelo y texto)."""
    return {
        "editable": contexto.operativa.editable,
        "productos": [
            p.model_dump(mode="json")
            for p in listar_productos(
                contexto,
                clase=clase,
                categoria_id=categoria,
                fabricante_id=fabricante,
                marca_equipo=marca_equipo,
                modelo_equipo_id=modelo,
                texto=q,
                activos=activos,
            )
        ],
    }


@router.post("/products", dependencies=_insumos_alta)
def post_producto(cuerpo: AltaProductoIn, contexto: ContextoDep) -> dict:
    return _producto_out(
        guardar_producto(
            contexto, **_datos_producto(cuerpo), clave=cuerpo.clave, nuevo=True
        )
    )


@router.put("/products/{clave}", dependencies=_insumos_edicion)
def put_producto(
    clave: str, cuerpo: ProductoIn, contexto: ContextoDep
) -> dict:
    """Editar producto, incluido el cambio de Clase (DEC-AJ-53)."""
    return _producto_out(
        guardar_producto(
            contexto, **_datos_producto(cuerpo), clave=clave, nuevo=False
        )
    )


# --- Clasificacion de insumos (DEC-AJ-14) -----------------------------------


class CategoriaInsumoIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    nombre: str = Field(min_length=1)
    activo: bool = True
    # Solo en el alta: la categoria de una subcategoria (CAT-…). Vacio: una
    # categoria de primer nivel. No cambia despues.
    padre_id: str | None = None
    # DEC-AJ-51: la Clase, solo en el alta (sin informar: la de su padre o
    # REPUESTO). No cambia despues.
    clase: ClaseProducto | None = None


class FabricanteRepuestoIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    nombre: str = Field(min_length=1)
    activo: bool = True


def clasificacion_out(contexto) -> dict:
    clasificacion = clasificacion_insumos(contexto)
    return {
        "categorias": [
            c.model_dump(mode="json") for c in clasificacion.categorias
        ],
        "fabricantes": [
            f.model_dump(mode="json") for f in clasificacion.fabricantes
        ],
        "modelos": [
            {
                "id": m.id,
                "marca": m.marca,
                "nombre": m.nombre,
                "activo": m.activo,
            }
            for m in clasificacion.modelos
        ],
    }


@router.get("/supply-classification", dependencies=_clasificacion_ver)
def get_clasificacion_admin(contexto: ContextoDep) -> dict:
    """Categorias, fabricantes y modelos, activos o no, y si se pueden
    editar (solo PostgreSQL)."""
    return {
        "editable": contexto.operativa.editable,
        **clasificacion_out(contexto),
    }


@router.post("/supply-categories", dependencies=_categorias_alta)
def post_categoria_insumo(
    cuerpo: CategoriaInsumoIn, contexto: ContextoDep
) -> dict:
    return guardar_categoria_insumo(
        contexto, **cuerpo.model_dump(), nuevo=True
    ).model_dump(mode="json")


@router.put("/supply-categories/{codigo}", dependencies=_categorias_edicion)
def put_categoria_insumo(
    codigo: str, cuerpo: CategoriaInsumoIn, contexto: ContextoDep
) -> dict:
    return guardar_categoria_insumo(
        contexto, codigo=codigo, **cuerpo.model_dump(), nuevo=False
    ).model_dump(mode="json")


@router.post("/supply-manufacturers", dependencies=_marcas_alta)
def post_fabricante_repuesto(
    cuerpo: FabricanteRepuestoIn, contexto: ContextoDep
) -> dict:
    return guardar_fabricante_repuesto(
        contexto, **cuerpo.model_dump(), nuevo=True
    ).model_dump(mode="json")


@router.put("/supply-manufacturers/{codigo}", dependencies=_marcas_edicion)
def put_fabricante_repuesto(
    codigo: str, cuerpo: FabricanteRepuestoIn, contexto: ContextoDep
) -> dict:
    return guardar_fabricante_repuesto(
        contexto, codigo=codigo, **cuerpo.model_dump(), nuevo=False
    ).model_dump(mode="json")


class SincronizarTiposIn(BaseModel):
    usuario_id: str = Field(min_length=1)


class PreguntaChecklistIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    tipo_equipo_id: str = Field(min_length=1)
    texto: str = Field(min_length=1)
    opciones: list[str] = Field(min_length=2)
    activa: bool = True
    orden: int = 0


@router.get("/checklist", dependencies=_checklist)
def get_checklist_admin(contexto: ContextoDep) -> dict:
    return catalogo_checklist(contexto, solo_vigentes=False)


@router.post("/equipment-types/sync", dependencies=_checklist)
def post_sincronizar_tipos(
    cuerpo: SincronizarTiposIn, contexto: ContextoDep
) -> dict:
    """DC12: actualiza la copia de los Tipos de Equipo desde el catalogo
    de Ventas (solo lectura). RMA no crea ni edita tipos: no hay alta ni
    edicion. 409 si la columna de origen no esta definida; 503 si el
    origen no responde (la copia no cambia)."""
    resultado = sincronizar_tipos_equipo(
        contexto, usuario_id=cuerpo.usuario_id
    )
    return {
        "campo": resultado.campo,
        "origen": resultado.origen,
        "fecha": resultado.fecha.isoformat(),
        "vigentes": resultado.vigentes,
        "nuevos": resultado.nuevos,
        "reactivados": resultado.reactivados,
        "dados_de_baja": resultado.dados_de_baja,
        "sin_cambios": resultado.sin_cambios,
    }


def _pregunta(contexto, codigo, cuerpo: PreguntaChecklistIn) -> dict:
    return guardar_pregunta(
        contexto,
        usuario_id=cuerpo.usuario_id,
        codigo=codigo,
        tipo_equipo_id=cuerpo.tipo_equipo_id,
        texto=cuerpo.texto,
        opciones=cuerpo.opciones,
        activa=cuerpo.activa,
        orden=cuerpo.orden,
    ).model_dump()


@router.post("/checklist-questions", dependencies=_checklist)
def post_pregunta(cuerpo: PreguntaChecklistIn, contexto: ContextoDep) -> dict:
    return _pregunta(contexto, None, cuerpo)


@router.put("/checklist-questions/{codigo}", dependencies=_checklist)
def put_pregunta(
    codigo: str, cuerpo: PreguntaChecklistIn, contexto: ContextoDep
) -> dict:
    return _pregunta(contexto, codigo, cuerpo)
