"""Persistencia de los catalogos del MVP en archivos JSON.

Un archivo por catalogo, cada uno con un array JSON:

    tipos_reparacion.json
    insumos.json
    movimientos_stock.json  (ingresos y ajustes manuales; historico del
                             stock fisico, que sigue viviendo en insumos)
    tipo_reparacion_insumos.json
    tipo_reparacion_requisitos.json  (opcional, DEC-AJ-14: requisitos por
                             categoria de cada Tipo; sin el archivo,
                             ninguno)
    estaciones.json
    tipo_reparacion_estaciones.json
    usuarios.json
    medios_pago.json        (opcional: sin el archivo, los predeterminados)
    empresa.json            (opcional, un objeto: identificacion en los
                             documentos; sin el archivo, la predeterminada)
    textos_legales.json     (opcional: versiones de los textos legales;
                             sin el archivo, los terminos iniciales)

Los catalogos se releen en cada consulta: son chicos y asi dos procesos
no trabajan sobre una copia en memoria desactualizada. Cuando el volumen
lo justifique, cachear es un cambio local a esta clase.
"""

from decimal import Decimal
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.domain.models import (
    DATOS_EMPRESA_PREDETERMINADOS,
    MEDIOS_PAGO_PREDETERMINADOS,
    TERMINOS_INICIALES,
    ClaseReparacion,
    CompatibilidadReparacion,
    DatosEmpresa,
    EstacionTrabajo,
    Insumo,
    MedioPago,
    MovimientoStock,
    TextoLegal,
    TipoReparacion,
    TipoReparacionEstacion,
    TipoReparacionInsumos,
    TipoReparacionRequisito,
    TipoTextoLegal,
    Usuario,
    VarianteReparacion,
)
from app.repositories.exceptions import (
    ConflictoDeEscrituraError,
    EntidadPersistidaNoEncontradaError,
    PersistenciaError,
)

from .base import asegurar_directorio, escribir_json_atomico, leer_json

ARCHIVO_TIPOS_REPARACION = "tipos_reparacion.json"
ARCHIVO_INSUMOS = "insumos.json"
ARCHIVO_MOVIMIENTOS_STOCK = "movimientos_stock.json"
ARCHIVO_TIPO_REPARACION_INSUMOS = "tipo_reparacion_insumos.json"
ARCHIVO_TIPO_REPARACION_REQUISITOS = "tipo_reparacion_requisitos.json"
ARCHIVO_ESTACIONES = "estaciones.json"
ARCHIVO_TIPO_REPARACION_ESTACIONES = "tipo_reparacion_estaciones.json"
ARCHIVO_USUARIOS = "usuarios.json"
ARCHIVO_MEDIOS_PAGO = "medios_pago.json"
ARCHIVO_EMPRESA = "empresa.json"
ARCHIVO_TEXTOS_LEGALES = "textos_legales.json"

ModeloT = TypeVar("ModeloT", bound=BaseModel)


class JsonCatalogosRepository:
    """Implementa ``CatalogosRepository`` sobre el filesystem."""

    def __init__(self, directorio: Path) -> None:
        self._directorio = asegurar_directorio(Path(directorio))

    @property
    def directorio(self) -> Path:
        """Directorio donde viven los archivos de catalogo."""
        return self._directorio

    # --- Tipos de Reparacion ---

    def anticipar(
        self,
        *,
        usuario_id: str | None = None,
        insumo_id: str | None = None,
        movimientos: bool = False,
    ) -> None:
        """Sin viajes a una base: no hay nada que anticipar."""

    def listar_tipos_reparacion(self) -> list[TipoReparacion]:
        return self._listar(ARCHIVO_TIPOS_REPARACION, TipoReparacion)

    def obtener_tipo_reparacion(self, tipo_id: str) -> TipoReparacion:
        return self._buscar_por_id(
            self.listar_tipos_reparacion(), tipo_id, "Tipo de Reparacion"
        )

    # --- Insumos ---

    def listar_insumos(self) -> list[Insumo]:
        return self._listar(ARCHIVO_INSUMOS, Insumo)

    def obtener_insumo(self, insumo_id: str) -> Insumo:
        return self._buscar_por_id(self.listar_insumos(), insumo_id, "Insumo")

    def bloquear_insumos(self, insumo_ids) -> None:
        """Nada: el lock de la unidad de trabajo JSON ya serializa los
        comandos que reservan, consumen o ajustan (DI-2)."""

    def actualizar_stock_insumo(
        self,
        insumo_id: str,
        nuevo_stock: Decimal,
    ) -> Insumo:
        """Reescribe el catalogo de insumos con el stock actualizado."""
        insumos = self.listar_insumos()
        posicion = next(
            (i for i, insumo in enumerate(insumos) if insumo.id == insumo_id),
            None,
        )
        if posicion is None:
            raise EntidadPersistidaNoEncontradaError(
                f"No existe el Insumo {insumo_id}"
            )

        actualizado = insumos[posicion].model_copy(
            update={"stock_fisico": nuevo_stock}
        )
        insumos[posicion] = actualizado
        self._guardar(ARCHIVO_INSUMOS, insumos)
        return actualizado

    # --- Movimientos operativos de stock ---

    def listar_movimientos_stock(self) -> list[MovimientoStock]:
        return self._listar(ARCHIVO_MOVIMIENTOS_STOCK, MovimientoStock)

    def registrar_movimiento_stock(
        self,
        movimiento: MovimientoStock,
    ) -> Insumo:
        """Agrega el movimiento al historico y fija el stock resultante.

        Sin transacciones entre archivos: se escribe primero el historico y
        despues el stock; si el stock falla, el historico vuelve a su
        estado anterior. Asi nunca queda un movimiento sin su efecto ni un
        stock cambiado sin su movimiento.
        """
        insumos = self.listar_insumos()
        posicion = next(
            (
                i
                for i, insumo in enumerate(insumos)
                if insumo.id == movimiento.insumo_id
            ),
            None,
        )
        if posicion is None:
            raise EntidadPersistidaNoEncontradaError(
                f"No existe el Insumo {movimiento.insumo_id}"
            )
        if insumos[posicion].stock_fisico != movimiento.stock_anterior:
            raise ConflictoDeEscrituraError(
                f"El stock fisico de {movimiento.insumo_id} cambio "
                f"({insumos[posicion].stock_fisico}, no "
                f"{movimiento.stock_anterior}): volve a intentarlo."
            )

        anteriores = self.listar_movimientos_stock()
        self._guardar(ARCHIVO_MOVIMIENTOS_STOCK, [*anteriores, movimiento])
        actualizado = insumos[posicion].model_copy(
            update={"stock_fisico": movimiento.stock_resultante}
        )
        insumos[posicion] = actualizado
        try:
            self._guardar(ARCHIVO_INSUMOS, insumos)
        except Exception:
            self._guardar(ARCHIVO_MOVIMIENTOS_STOCK, anteriores)
            raise
        return actualizado

    # --- Insumos previstos por Tipo de Reparacion ---

    def listar_tipo_reparacion_insumos(self) -> list[TipoReparacionInsumos]:
        return self._listar(
            ARCHIVO_TIPO_REPARACION_INSUMOS, TipoReparacionInsumos
        )

    def listar_tipo_reparacion_requisitos(
        self,
    ) -> list[TipoReparacionRequisito]:
        """DEC-AJ-14: opcional; sin el archivo, ningun Tipo tiene
        requisitos (la administracion es de PostgreSQL)."""
        archivo = self._directorio / ARCHIVO_TIPO_REPARACION_REQUISITOS
        if not archivo.exists():
            return []
        return self._listar(
            ARCHIVO_TIPO_REPARACION_REQUISITOS, TipoReparacionRequisito
        )

    # --- Catalogo de reparaciones (DEC-AJ-31 y 32) ---
    # Su administracion y su carga son de PostgreSQL: en JSON no hay
    # Tipos de nivel 1 ni variantes, y los tipos quedan sin clasificar.

    def listar_clases_reparacion(self) -> list[ClaseReparacion]:
        return []

    def listar_variantes_reparacion(self) -> list[VarianteReparacion]:
        return []

    def listar_compatibilidades_reparacion(
        self,
    ) -> list[CompatibilidadReparacion]:
        return []

    # --- Estaciones de trabajo ---

    def listar_estaciones(self) -> list[EstacionTrabajo]:
        return self._listar(ARCHIVO_ESTACIONES, EstacionTrabajo)

    def obtener_estacion(self, estacion_id: str) -> EstacionTrabajo:
        return self._buscar_por_id(
            self.listar_estaciones(), estacion_id, "Estacion de Trabajo"
        )

    def listar_tipo_reparacion_estaciones(
        self,
    ) -> list[TipoReparacionEstacion]:
        return self._listar(
            ARCHIVO_TIPO_REPARACION_ESTACIONES, TipoReparacionEstacion
        )

    # --- Usuarios ---

    def listar_usuarios(self) -> list[Usuario]:
        return self._listar(ARCHIVO_USUARIOS, Usuario)

    def obtener_usuario(self, usuario_id: str) -> Usuario:
        return self._buscar_por_id(
            self.listar_usuarios(), usuario_id, "Usuario"
        )

    def obtener_usuario_por_identidad(
        self, auth_user_id: str
    ) -> Usuario | None:
        """En JSON, el vinculo es un campo opcional ``auth_user_id`` de
        ``usuarios.json`` (solo para desarrollo y tests)."""
        ruta = self._directorio / ARCHIVO_USUARIOS
        if not ruta.is_file():
            return None
        for dato in leer_json(ruta):
            if dato.get("auth_user_id") == auth_user_id:
                return Usuario.model_validate(dato)
        return None

    # --- Medios de pago ---

    def listar_medios_pago(self) -> list[MedioPago]:
        if not (self._directorio / ARCHIVO_MEDIOS_PAGO).is_file():
            return list(MEDIOS_PAGO_PREDETERMINADOS)
        return self._listar(ARCHIVO_MEDIOS_PAGO, MedioPago)

    def obtener_medio_pago(self, medio_id: str) -> MedioPago:
        return self._buscar_por_id(
            self.listar_medios_pago(), medio_id, "Medio de pago"
        )

    # --- Identificacion de la empresa en los documentos ---

    def obtener_datos_empresa(self) -> DatosEmpresa:
        ruta = self._directorio / ARCHIVO_EMPRESA
        if not ruta.is_file():
            return DATOS_EMPRESA_PREDETERMINADOS.model_copy()
        try:
            return DatosEmpresa.model_validate(leer_json(ruta))
        except ValidationError as error:
            raise PersistenciaError(
                f"El archivo {ruta} no es valido: {error}"
            ) from error

    # --- Textos legales versionados (DEC-AJ-09) ---

    def listar_textos_legales(self, tipo: TipoTextoLegal) -> list[TextoLegal]:
        """Las versiones del archivo o, sin el, los terminos iniciales.

        En el modo JSON no se publican versiones (la configuracion es de
        solo lectura): el archivo permite probar otra version a mano.
        """
        ruta = self._directorio / ARCHIVO_TEXTOS_LEGALES
        if ruta.is_file():
            textos = self._listar(ARCHIVO_TEXTOS_LEGALES, TextoLegal)
        else:
            textos = [TERMINOS_INICIALES.model_copy(deep=True)]
        return sorted(
            (t for t in textos if t.tipo is tipo), key=lambda t: t.version
        )

    def obtener_texto_legal_vigente(
        self, tipo: TipoTextoLegal
    ) -> TextoLegal | None:
        versiones = self.listar_textos_legales(tipo)
        return versiones[-1] if versiones else None

    # --- Interno ---

    def _listar(
        self,
        archivo: str,
        modelo: type[ModeloT],
    ) -> list[ModeloT]:
        """Carga un catalogo completo. Si no existe, esta vacio."""
        ruta = self._directorio / archivo
        if not ruta.is_file():
            return []

        datos = leer_json(ruta)
        if not isinstance(datos, list):
            raise PersistenciaError(
                f"El catalogo {ruta} deberia ser un array JSON."
            )

        try:
            return [modelo.model_validate(fila) for fila in datos]
        except ValidationError as error:
            raise PersistenciaError(
                f"El catalogo {ruta} tiene filas invalidas: {error}"
            ) from error

    def _guardar(self, archivo: str, entidades: list[ModeloT]) -> None:
        escribir_json_atomico(
            self._directorio / archivo,
            [entidad.model_dump(mode="json") for entidad in entidades],
        )

    @staticmethod
    def _buscar_por_id(
        entidades: list[ModeloT],
        entidad_id: str,
        etiqueta: str,
    ) -> ModeloT:
        for entidad in entidades:
            if getattr(entidad, "id", None) == entidad_id:
                return entidad
        raise EntidadPersistidaNoEncontradaError(
            f"No existe el {etiqueta} {entidad_id}"
        )
