"""PDF originales de la conciliacion de inventario (DEC-AJ-67, §7 del
diseño: docs/ajuste-inventario-pdf-discovery.md).

El mismo bucket privado y el mismo adaptador que las fotos
(``AlmacenFotos``), sin recursos nuevos, bajo el prefijo
``conciliaciones/`` y direccionados por contenido:
``conciliaciones/<sha256>.pdf``. Una huella es un objeto.

- ``asegurar`` guarda el PDF sin pisar nada: si el objeto ya existe (un
  reintento, o una carrera entre dos subidas), se lee y se compara su
  huella. Es idempotente: la aplicacion lo llama antes de la transaccion y
  de nuevo dentro, con el cerrojo tomado, para no confirmar una conciliacion
  cuyo documento no esta o no coincide.
- ``obtener_verificado`` devuelve los bytes solo si su SHA-256 es el
  registrado.

La clave nunca llega al cliente: el backend sirve los bytes.
"""

import hashlib
import re

from .fotos import (
    AlmacenFotos,
    AlmacenFotosError,
    AlmacenObjetoExistenteError,
    AlmacenObjetoInexistenteError,
    ObjetoFoto,
)

PREFIJO_CONCILIACIONES = "conciliaciones/"
TIPO_PDF = "application/pdf"
_HUELLA = re.compile(r"[0-9a-f]{64}")


class DocumentoNoDisponibleError(AlmacenFotosError):
    """No se pudo guardar o leer el documento: se reintenta (503)."""


class DocumentoInexistenteError(DocumentoNoDisponibleError):
    """El documento no esta en el almacenamiento."""


class DocumentoAlteradoError(Exception):
    """El objeto guardado no tiene la huella registrada: no se entrega ni
    se usa. Es un error de integridad, no de disponibilidad."""

    def __init__(self, clave: str, esperada: str, encontrada: str) -> None:
        super().__init__(
            f"El documento {clave} no coincide con su huella registrada."
        )
        self.clave = clave
        self.esperada = esperada
        self.encontrada = encontrada


def huella_sha256(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def clave_documento(huella: str) -> str:
    """``conciliaciones/<sha256>.pdf``; la huella en hexadecimal."""
    if not _HUELLA.fullmatch(huella or ""):
        raise ValueError("La huella del documento no es un SHA-256.")
    return f"{PREFIJO_CONCILIACIONES}{huella}.pdf"


class DocumentosConciliacion:
    """Los PDF de las conciliaciones sobre un ``AlmacenFotos``."""

    def __init__(self, almacen: AlmacenFotos) -> None:
        self._almacen = almacen

    def _leer(self, clave: str) -> bytes | None:
        try:
            return self._almacen.obtener(clave)
        except AlmacenObjetoInexistenteError:
            return None
        except AlmacenFotosError as error:
            raise DocumentoNoDisponibleError(
                "No se pudo leer el documento del almacenamiento."
            ) from error

    def _comparar(self, clave: str, huella: str, datos: bytes) -> None:
        encontrada = huella_sha256(datos)
        if encontrada != huella:
            raise DocumentoAlteradoError(clave, huella, encontrada)

    def asegurar(self, contenido: bytes) -> str:
        """El objeto del PDF, guardado y verificado; devuelve su clave."""
        huella = huella_sha256(contenido)
        clave = clave_documento(huella)
        existente = self._leer(clave)
        if existente is not None:
            self._comparar(clave, huella, existente)
            return clave
        try:
            self._almacen.guardar(clave, contenido, TIPO_PDF)
        except AlmacenObjetoExistenteError:
            # Otra subida lo guardo entre la lectura y la escritura.
            existente = self._leer(clave)
            if existente is None:
                raise DocumentoNoDisponibleError(
                    "El documento cambió durante la subida."
                ) from None
            self._comparar(clave, huella, existente)
        except AlmacenFotosError as error:
            raise DocumentoNoDisponibleError(
                "No se pudo guardar el documento en el almacenamiento."
            ) from error
        return clave

    def obtener_verificado(self, clave: str, huella: str) -> bytes:
        datos = self._leer(clave)
        if datos is None:
            raise DocumentoInexistenteError(
                "El documento original no está en el almacenamiento."
            )
        self._comparar(clave, huella, datos)
        return datos

    def listar(self) -> list[ObjetoFoto]:
        try:
            return self._almacen.listar(PREFIJO_CONCILIACIONES)
        except AlmacenFotosError as error:
            raise DocumentoNoDisponibleError(
                "No se pudo listar el almacenamiento de documentos."
            ) from error

    def eliminar(self, clave: str) -> None:
        if not clave.startswith(PREFIJO_CONCILIACIONES):
            raise ValueError("Solo se eliminan documentos de conciliaciones.")
        try:
            self._almacen.eliminar(clave)
        except AlmacenObjetoInexistenteError:
            return  # QA etapa 3, F7: ya no estaba (otra limpieza)
        except AlmacenFotosError as error:
            raise DocumentoNoDisponibleError(
                f"No se pudo eliminar {clave}."
            ) from error


__all__ = [
    "PREFIJO_CONCILIACIONES",
    "TIPO_PDF",
    "DocumentoAlteradoError",
    "DocumentoInexistenteError",
    "DocumentoNoDisponibleError",
    "DocumentosConciliacion",
    "clave_documento",
    "huella_sha256",
]
