"""``UsuariosRepository`` sobre PostgreSQL (VAL-37, DEC-AJ-48).

Alta, datos, estado de la credencial y su auditoria
(``rma.cambio_configuracion``, entidad USUARIO), en la transaccion del
comando. Las asignaciones de rol reutilizan las consultas de DC27A.
"""

from collections.abc import Sequence
from datetime import datetime

from app.domain.models import CambioConfiguracion
from app.repositories.exceptions import (
    EntidadPersistidaNoEncontradaError,
    PersistenciaError,
)
from app.repositories.usuarios import EstadoCredencial, NuevoUsuario

from .codigos import reservar_codigo
from .configuracion import _AGREGAR_ROLES, _INSERTAR_CAMBIO
from .consultas import ESCRITURA, LECTURA, consulta
from .transaccion import UnidadDeTrabajoPostgres

_ESTADO = consulta(
    "usuarios.estado",
    """
    SELECT codigo, nombre, activo, email, auth_user_id::text AS cuenta_id,
           debe_cambiar_contrasena, contrasena_temporal_hasta,
           intentos_contrasena, contrasena_bloqueada_hasta
      FROM rma.usuario
     WHERE codigo = %(codigo)s
       FOR UPDATE
    """,
    modo=ESCRITURA,
)
_ADMINISTRADORES = consulta(
    "usuarios.administradores_activos",
    """
    SELECT u.codigo
      FROM rma.usuario u
      JOIN rma.usuario_rol ur ON ur.usuario_id = u.id
      JOIN rma.rol r ON r.id = ur.rol_id
     WHERE u.activo AND r.codigo = 'ADMINISTRADOR'
     ORDER BY u.codigo
       FOR UPDATE OF u
    """,
    modo=ESCRITURA,
)
_CODIGO_DE_ACCESO = consulta(
    "usuarios.codigo_de_acceso",
    "SELECT codigo FROM rma.usuario WHERE lower(email) = lower(%(email)s)",
    modo=LECTURA,
)
_INSERTAR = consulta(
    "usuarios.insertar",
    """
    INSERT INTO rma.usuario
        (codigo, nombre, email, activo, debe_cambiar_contrasena,
         contrasena_temporal_hasta, orden, creado_en, modificado_en)
    SELECT %(codigo)s, %(nombre)s, %(email)s, true, %(debe_cambiar)s,
           %(temporal_hasta)s, coalesce(max(orden), 0) + 1,
           %(fecha)s, %(fecha)s
      FROM rma.usuario
    """,
    modo=ESCRITURA,
)
_VINCULAR = consulta(
    "usuarios.vincular",
    """
    UPDATE rma.usuario
       SET auth_user_id = %(cuenta)s::uuid, email = %(email)s
     WHERE codigo = %(codigo)s AND auth_user_id IS NULL
    """,
    modo=ESCRITURA,
)
_DATOS = consulta(
    "usuarios.datos",
    """
    UPDATE rma.usuario SET nombre = %(nombre)s, activo = %(activo)s
     WHERE codigo = %(codigo)s
    """,
    modo=ESCRITURA,
)
_TEMPORAL = consulta(
    "usuarios.temporal",
    """
    UPDATE rma.usuario
       SET debe_cambiar_contrasena = true,
           contrasena_temporal_hasta = %(hasta)s,
           sesiones_desde = %(sesiones_desde)s,
           intentos_contrasena = 0,
           contrasena_bloqueada_hasta = NULL
     WHERE codigo = %(codigo)s
    """,
    modo=ESCRITURA,
)
# Al llegar al maximo, el bloqueo y el contador de nuevo en cero: vencido
# el bloqueo, vuelven a contar los intentos.
_FALLO = consulta(
    "usuarios.fallo",
    """
    UPDATE rma.usuario
       SET intentos_contrasena = CASE
               WHEN intentos_contrasena + 1 >= %(maximo)s THEN 0
               ELSE intentos_contrasena + 1 END,
           contrasena_bloqueada_hasta = CASE
               WHEN intentos_contrasena + 1 >= %(maximo)s THEN %(hasta)s
               ELSE contrasena_bloqueada_hasta END
     WHERE codigo = %(codigo)s
    RETURNING contrasena_bloqueada_hasta
    """,
    modo=ESCRITURA,
)
_PERSONAL = consulta(
    "usuarios.personal",
    """
    UPDATE rma.usuario
       SET debe_cambiar_contrasena = false,
           contrasena_temporal_hasta = NULL,
           sesiones_desde = %(sesiones_desde)s,
           intentos_contrasena = 0,
           contrasena_bloqueada_hasta = NULL,
           contrasena_cambiada_en = %(fecha)s
     WHERE codigo = %(codigo)s
    """,
    modo=ESCRITURA,
)


class PostgresUsuariosRepository:
    def __init__(self, unidad: UnidadDeTrabajoPostgres) -> None:
        self._unidad = unidad

    def _ejecutor(self):
        if not self._unidad.en_curso():
            raise PersistenciaError(
                "Administrar usuarios exige una transaccion en curso."
            )
        return self._unidad.ejecutor()

    def _uno(self, consulta_, parametros, codigo: str) -> None:
        if self._ejecutor().ejecutar(consulta_, parametros) != 1:
            raise EntidadPersistidaNoEncontradaError(
                f"No existe el usuario {codigo}"
            )

    def estado(self, codigo: str) -> EstadoCredencial | None:
        fila = self._ejecutor().fila(_ESTADO, {"codigo": codigo})
        if fila is None:
            return None
        return EstadoCredencial(
            codigo=fila.codigo,
            nombre=fila.nombre,
            activo=fila.activo,
            email=fila.email,
            cuenta_id=fila.cuenta_id,
            debe_cambiar_contrasena=fila.debe_cambiar_contrasena,
            contrasena_temporal_hasta=fila.contrasena_temporal_hasta,
            intentos_contrasena=fila.intentos_contrasena,
            contrasena_bloqueada_hasta=fila.contrasena_bloqueada_hasta,
        )

    def administradores_activos(self) -> list[str]:
        return [f.codigo for f in self._ejecutor().filas(_ADMINISTRADORES)]

    def codigo_de_acceso(self, email: str) -> str | None:
        fila = self._ejecutor().fila(_CODIGO_DE_ACCESO, {"email": email})
        return None if fila is None else fila.codigo

    def siguiente_codigo(self) -> str:
        self._ejecutor()
        return reservar_codigo(self._unidad, "USR")

    def insertar(
        self, usuario: NuevoUsuario, *, actor: str, fecha: datetime
    ) -> None:
        ejecutor = self._ejecutor()
        ejecutor.ejecutar(
            _INSERTAR,
            {
                "codigo": usuario.codigo,
                "nombre": usuario.nombre,
                "email": usuario.email,
                "debe_cambiar": usuario.contrasena_temporal_hasta is not None,
                "temporal_hasta": usuario.contrasena_temporal_hasta,
                "fecha": fecha,
            },
        )
        ejecutor.ejecutar(
            _AGREGAR_ROLES,
            {
                "usuario": usuario.codigo,
                "roles": [rol.value for rol in usuario.roles],
                "fecha": fecha,
                "actor": actor,
            },
        )

    def vincular(self, codigo: str, *, cuenta_id: str, email: str) -> None:
        if (
            self._ejecutor().ejecutar(
                _VINCULAR,
                {"codigo": codigo, "cuenta": cuenta_id, "email": email},
            )
            != 1
        ):
            raise PersistenciaError(
                f"El usuario {codigo} no existe o ya tiene una cuenta."
            )

    def guardar_datos(self, codigo: str, *, nombre: str, activo: bool) -> None:
        self._uno(
            _DATOS,
            {"codigo": codigo, "nombre": nombre, "activo": activo},
            codigo,
        )

    def marcar_temporal(
        self, codigo: str, *, hasta: datetime, sesiones_desde: datetime
    ) -> None:
        self._uno(
            _TEMPORAL,
            {
                "codigo": codigo,
                "hasta": hasta,
                "sesiones_desde": sesiones_desde,
            },
            codigo,
        )

    def registrar_fallo(
        self, codigo: str, *, maximo: int, bloqueo_hasta: datetime
    ) -> datetime | None:
        fila = self._ejecutor().fila(
            _FALLO,
            {"codigo": codigo, "maximo": maximo, "hasta": bloqueo_hasta},
        )
        if fila is None:
            raise EntidadPersistidaNoEncontradaError(
                f"No existe el usuario {codigo}"
            )
        return fila.contrasena_bloqueada_hasta

    def contrasena_personal(
        self, codigo: str, *, fecha: datetime, sesiones_desde: datetime
    ) -> None:
        self._uno(
            _PERSONAL,
            {
                "codigo": codigo,
                "fecha": fecha,
                "sesiones_desde": sesiones_desde,
            },
            codigo,
        )

    def auditar(self, cambios: Sequence[CambioConfiguracion]) -> None:
        ejecutor = self._ejecutor()
        for cambio in cambios:
            insertados = ejecutor.ejecutar(
                _INSERTAR_CAMBIO,
                {
                    "entidad": cambio.entidad.value,
                    "clave": cambio.clave,
                    "campo": cambio.campo,
                    "anterior": cambio.valor_anterior,
                    "nuevo": cambio.valor_nuevo,
                    "usuario": cambio.usuario_id,
                    "fecha": cambio.fecha,
                    "importacion": None,
                },
            )
            if insertados != 1:
                raise PersistenciaError(
                    f"El usuario {cambio.usuario_id} no existe en la base."
                )
