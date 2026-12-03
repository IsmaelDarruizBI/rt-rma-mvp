"""B7: medicion de la aplicacion de una conciliacion (y de CONC-0000).

Un registro estructurado por operacion, siempre activo (no solo en el
UAT), con el mismo registro de mediciones y la misma correlacion que la
lectura del PDF (B2: ``app.core.medicion`` y ``app.core.correlacion``):

- ``total_ms``: desde que se crea la medicion hasta el final (confirmada,
  rechazada o revertida);
- ``lectura_pdf_ms`` y ``almacenamiento_ms``: antes de la transaccion;
- ``espera_cerrojo_ms`` y ``espera_productos_ms`` (su suma,
  ``espera_bloqueos_ms``): el tiempo **esperando** el cerrojo de la
  conciliacion y los bloqueos de fila de todos los productos;
- ``bloqueo_cerrojo_ms`` y ``bloqueo_productos_ms``: el tiempo durante el
  que se **retienen**, desde que se obtienen hasta la confirmacion o la
  reversion (los bloqueos de PostgreSQL se sueltan al terminar la
  transaccion);
- ``lectura_estado_ms``, ``plan_ms``, ``documento_ms`` y ``escritura_ms``:
  los tramos dentro de la transaccion;
- ``transaccion_ms``: desde que empieza el bloque transaccional de la
  conciliacion hasta la confirmacion o la reversion. Si se une a la
  transaccion de la clave de idempotencia, esa transaccion empezo un
  instante antes (una consulta);
- ``productos``, ``movimientos``, ``conciliacion``, ``resultado``,
  ``codigo`` del rechazo y ``etapa`` en la que termino.

Quien crea la medicion la emite, despues de saber si la transaccion se
confirmo: la API (despues de la clave de idempotencia) o el caso de uso,
si la transaccion es suya. Nunca el contenido del PDF, filas, SKU, nombres,
cantidades, mensajes de error ni credenciales. Medir nunca cambia el
resultado: los errores de la medicion se ignoran.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from app.core import correlacion
from app.core import medicion as mediciones

EVENTO = "aplicacion_conciliacion"
# Resultados.
APLICADA = "aplicada"
YA_REGISTRADA = "ya_registrada"
REPETIDA = "repetida"
RECHAZADA = "rechazada"
ERROR = "error"


def _codigo(error: BaseException) -> str:
    """El codigo del rechazo, nunca su mensaje (puede citar SKU)."""
    codigo = getattr(error, "codigo", None)
    if isinstance(codigo, str) and codigo.isupper() and len(codigo) <= 64:
        return codigo
    return type(error).__name__


class MedicionConciliacion:
    def __init__(
        self,
        operacion: str,
        *,
        reloj: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.operacion = operacion
        self._reloj = reloj
        self._inicio = reloj()
        self._marcas: dict[str, float] = {}
        self.datos: dict = {}
        self.etapa = "inicio"
        # El resultado que fija el caso de uso (por ejemplo, ya_registrada).
        self.resultado: str | None = None
        self.emitida = False

    # --- Registro de lo que pasa ---------------------------------------------

    def marcar(self, nombre: str) -> None:
        try:
            self._marcas[nombre] = self._reloj()
            self.etapa = nombre
        except Exception:  # noqa: BLE001
            pass

    @contextmanager
    def tramo(self, nombre: str) -> Iterator[None]:
        inicio = self._reloj()
        self.etapa = nombre
        try:
            yield
        finally:
            try:
                self.datos[f"{nombre}_ms"] = self._ms(self._reloj() - inicio)
            except Exception:  # noqa: BLE001
                pass

    def contar(self, **valores) -> None:
        self.datos.update(valores)

    @property
    def transaccion_iniciada(self) -> bool:
        return "transaccion_inicio" in self._marcas

    # --- Emision -------------------------------------------------------------

    @staticmethod
    def _ms(segundos: float) -> int:
        return round(segundos * 1000)

    def _entre(self, desde: str, hasta: float | None) -> int | None:
        inicio = self._marcas.get(desde)
        if inicio is None or hasta is None:
            return None
        return self._ms(hasta - inicio)

    def resumen(self, *, resultado: str, codigo: str | None = None) -> dict:
        fin = self._reloj()
        cierre = self._marcas.get("confirmada", fin)
        inicio_espera = self._marcas.get("espera_bloqueos_inicio")
        cerrojo = self._marcas.get("cerrojo_tomado")
        productos = self._marcas.get("productos_bloqueados")
        espera_cerrojo = (
            self._ms(cerrojo - inicio_espera)
            if cerrojo is not None and inicio_espera is not None
            else None
        )
        espera_productos = (
            self._ms(productos - cerrojo)
            if productos is not None and cerrojo is not None
            else None
        )
        return {
            "correlacion": correlacion.actual(),
            "operacion": self.operacion,
            "resultado": resultado,
            "codigo": codigo,
            "etapa": self.etapa,
            "confirmada": "confirmada" in self._marcas,
            "total_ms": self._ms(fin - self._inicio),
            "transaccion_ms": self._entre("transaccion_inicio", cierre),
            "espera_cerrojo_ms": espera_cerrojo,
            "espera_productos_ms": espera_productos,
            "espera_bloqueos_ms": (
                espera_cerrojo + espera_productos
                if espera_cerrojo is not None and espera_productos is not None
                else espera_cerrojo
            ),
            "bloqueo_cerrojo_ms": self._entre("cerrojo_tomado", cierre),
            "bloqueo_productos_ms": self._entre(
                "productos_bloqueados", cierre
            ),
            **{
                clave: self.datos.get(clave)
                for clave in (
                    "lectura_pdf_ms",
                    "almacenamiento_ms",
                    "lectura_estado_ms",
                    "plan_ms",
                    "documento_ms",
                    "escritura_ms",
                    "productos",
                    "movimientos",
                    "conciliacion",
                )
            },
        }

    def emitir(
        self,
        *,
        resultado: str | None = None,
        error: BaseException | None = None,
    ) -> None:
        """Una sola vez. Con ``error``: rechazada (error de dominio) o
        error; sin ``resultado`` ni ``error``: aplicada si hubo
        transaccion, repetida si no (la clave de idempotencia devolvio la
        respuesta guardada)."""
        if self.emitida:
            return
        self.emitida = True
        try:
            if error is not None:
                from app.services import DomainError

                datos = self.resumen(
                    resultado=(
                        RECHAZADA if isinstance(error, DomainError) else ERROR
                    ),
                    codigo=_codigo(error),
                )
            else:
                datos = self.resumen(
                    resultado=resultado
                    or self.resultado
                    or (APLICADA if self.transaccion_iniciada else REPETIDA)
                )
        except Exception:  # noqa: BLE001 - medir nunca cambia el resultado
            return
        mediciones.registrar(EVENTO, datos)


__all__ = [
    "APLICADA",
    "ERROR",
    "EVENTO",
    "RECHAZADA",
    "REPETIDA",
    "YA_REGISTRADA",
    "MedicionConciliacion",
]
