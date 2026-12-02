"""Contrato de la administracion de catalogos (DC23, DC23AUD).

Cada escritura guarda el catalogo y su auditoria en la misma transaccion
(diseno logico V1.4, seccion 4). Solo la implementa PostgreSQL: DC23 pide
la administracion sobre la persistencia definitiva, no sobre los JSON.
"""

from collections.abc import Collection, Sequence
from datetime import datetime
from typing import Protocol

from app.domain.models import (
    CambioConfiguracion,
    ClaseReparacion,
    CompatibilidadReparacion,
    EntidadConfiguracion,
    EstacionTrabajo,
    ImportacionPrecios,
    ModeloEquipo,
    PrecioTipoModelo,
    RolUsuario,
    TipoReparacion,
    TipoReparacionInsumos,
    TipoReparacionRequisito,
    VarianteReparacion,
)


class ConfiguracionRepository(Protocol):
    def reservar_codigo(self, prefijo: str) -> str:
        """El codigo siguiente libre de ``prefijo`` (CFG-01), dentro de la
        transaccion del alta."""
        ...

    def guardar_tipo_reparacion(
        self,
        tipo: TipoReparacion,
        *,
        nuevo: bool,
        cambios: Sequence[CambioConfiguracion],
    ) -> None:
        """Alta o edicion del Tipo, con sus cambios auditados."""
        ...

    def clasificar_tipo_reparacion(
        self,
        tipo_id: str,
        *,
        clase_id: str,
        variante_id: str,
        cambios: Sequence[CambioConfiguracion],
    ) -> None:
        """DEC-AJ-38: vincula un Tipo existente y sin clasificar a su Tipo
        de nivel 1 y su Variante. No cambia nada mas del Tipo."""
        ...

    def registrar_cambios(
        self, cambios: Sequence[CambioConfiguracion]
    ) -> None:
        """Registra cambios de configuracion en la transaccion en curso
        (DEC-AJ-36: las equivalencias de modelos)."""
        ...

    def guardar_variante_reparacion(
        self,
        variante: VarianteReparacion,
        *,
        nuevo: bool,
        cambios: Sequence[CambioConfiguracion],
    ) -> None:
        """DEC-AJ-31: alta o edicion de una Variante de Reparacion."""
        ...

    def guardar_clase_reparacion(
        self,
        clase: ClaseReparacion,
        *,
        nuevo: bool,
        cambios: Sequence[CambioConfiguracion],
    ) -> None:
        """DEC-AJ-31: alta o edicion de un Tipo de Reparacion de nivel 1."""
        ...

    def guardar_compatibilidades(
        self,
        compatibilidades: Sequence[CompatibilidadReparacion],
        cambios: Sequence[CambioConfiguracion],
    ) -> None:
        """DEC-AJ-32: alta o cambio de vigencia de compatibilidades Tipo +
        Variante + Modelo, en bloque, con su auditoria."""
        ...

    def registrar_carga_catalogo(
        self,
        *,
        carga_id: str,
        usuario_id: str,
        fecha: datetime,
        huella: str,
        resumen: str,
    ) -> None:
        """DEC-AJ-33: registra una carga inicial aplicada (resumen JSON)."""
        ...

    def guardar_modelo_equipo(
        self,
        modelo: ModeloEquipo,
        *,
        nuevo: bool,
        cambios: Sequence[CambioConfiguracion],
    ) -> None:
        """Alta o edicion de un modelo de equipo (DEC-AJ-12, D-12.5), con
        sus cambios auditados. ``CodigoExistenteError`` si ya existe el
        codigo o la misma marca, modelo y variante."""
        ...

    def guardar_precios_modelo(
        self,
        precios: Sequence[PrecioTipoModelo],
        cambios: Sequence[CambioConfiguracion],
    ) -> None:
        """Fija o retira (``precio`` None) precios por modelo en bloque, con
        su auditoria, en la transaccion en curso: todo o nada (DEC-AJ-12;
        la importacion masiva de DEC-AJ-13 usa esta misma escritura)."""
        ...

    def bloquear_precios_modelo(self) -> None:
        """DEC-AJ-58: serializa las escrituras de precios por modelo en la
        transaccion en curso (la importacion, la matriz de Precios y la
        edicion individual). Se llama antes de leer los precios vigentes:
        lo que se lea despues ya incluye lo que otro guardo antes."""
        ...

    def registrar_importacion_precios(
        self, importacion: ImportacionPrecios
    ) -> None:
        """Registra una importacion masiva de precios por modelo
        (DEC-AJ-13) en la transaccion en curso, antes que sus cambios: la
        auditoria de cada uno la referencia."""
        ...

    def guardar_insumos_necesarios(
        self,
        tipo_reparacion_id: str,
        previstos: Sequence[TipoReparacionInsumos],
        requisitos: Sequence[TipoReparacionRequisito],
        cambios: Sequence[CambioConfiguracion],
    ) -> None:
        """DEC-AJ-14: los insumos previstos concretos del Tipo (reemplazan
        el conjunto) y sus requisitos por categoria (alta, cambio o
        desactivacion; nunca se borran), con su auditoria, en la
        transaccion en curso."""
        ...

    def guardar_tipos_de_mesa(
        self,
        estacion_id: str,
        tipo_ids: Collection[str],
        cambio: CambioConfiguracion,
    ) -> None:
        """Reemplaza los Tipos habilitados de la Mesa, con su auditoria."""
        ...

    def guardar_mesa(
        self,
        mesa: "EstacionTrabajo",
        *,
        nuevo: bool,
        cambios: Sequence[CambioConfiguracion],
    ) -> None:
        """VAL-11: alta (codigo ya reservado) o edicion de una Mesa."""
        ...

    def relaciones_de_catalogo(
        self, tabla: str, codigo: str, *, bloquear: bool = True
    ) -> list[tuple[str, int]] | None:
        """VAL-11: por tabla, cuantas filas referencian la fila del catalogo
        (``None`` si no existe). Bloquea la fila (para eliminarla despues)
        salvo con ``bloquear=False``, que solo lee."""
        ...

    def eliminar_de_catalogo(
        self,
        tabla: str,
        codigo: str,
        *,
        con_configuracion: Sequence[str],
        cambio: CambioConfiguracion,
    ) -> None:
        """VAL-11: borra la fila (y antes su configuracion propia de
        ``con_configuracion``, p. ej. los tipos habilitados de una Mesa), con
        su auditoria. La base rechaza el borrado si algo mas la referencia."""
        ...

    def guardar_roles_de_usuario(
        self,
        usuario_id: str,
        roles: Sequence[RolUsuario],
        cambio: CambioConfiguracion,
    ) -> None:
        """Reemplaza los roles del usuario, con su auditoria (DC27A)."""
        ...

    def guardar_permiso(
        self,
        codigo: str,
        roles: Sequence[RolUsuario],
        cambio: CambioConfiguracion,
    ) -> None:
        """Fija los roles de un permiso configurable, con su auditoria."""
        ...

    def leer_permisos(self) -> dict[str, tuple[RolUsuario, ...]]:
        """Los permisos configurados (sin fila rige el predeterminado)."""
        ...

    def listar_cambios(
        self,
        *,
        entidad: EntidadConfiguracion | None = None,
        clave: str | None = None,
    ) -> list[CambioConfiguracion]:
        """La auditoria, de la mas vieja a la mas nueva."""
        ...
