"""B7: la medicion de la aplicacion de una conciliacion, sin base (reloj
simulado). La prueba con PostgreSQL, la API y bloqueos reales esta en
``tests/postgres/test_medicion_conciliacion_postgres.py``."""

import json

import pytest

from app.application import medicion_conciliacion as mc
from app.core import correlacion
from app.services.conciliacion_inventario import RecuentoInvalidoError

CAMPOS = {
    "almacenamiento_ms",
    "bloqueo_cerrojo_ms",
    "bloqueo_productos_ms",
    "codigo",
    "conciliacion",
    "confirmada",
    "correlacion",
    "documento_ms",
    "escritura_ms",
    "espera_bloqueos_ms",
    "espera_cerrojo_ms",
    "espera_productos_ms",
    "etapa",
    "lectura_estado_ms",
    "lectura_pdf_ms",
    "movimientos",
    "operacion",
    "plan_ms",
    "productos",
    "resultado",
    "total_ms",
    "transaccion_ms",
}


class Reloj:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t

    def avanzar(self, segundos):
        self.t += segundos


@pytest.fixture
def emitidas(monkeypatch):
    vistas: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        mc.mediciones,
        "registrar",
        lambda evento, datos: vistas.append((evento, dict(datos))),
    )
    return vistas


def _recorrido(reloj, medicion):
    with medicion.tramo("lectura_pdf"):
        reloj.avanzar(1.0)
    with medicion.tramo("almacenamiento"):
        reloj.avanzar(0.2)
    medicion.marcar("transaccion_inicio")
    medicion.marcar("espera_bloqueos_inicio")
    reloj.avanzar(0.5)  # esperando el cerrojo
    medicion.marcar("cerrojo_tomado")
    reloj.avanzar(0.25)  # esperando los productos
    medicion.marcar("productos_bloqueados")
    with medicion.tramo("plan"):
        reloj.avanzar(0.3)
    with medicion.tramo("escritura"):
        reloj.avanzar(0.4)
    medicion.contar(productos=279, movimientos=12, conciliacion="CONC-0007")


def test_separa_la_espera_de_la_retencion_de_los_bloqueos(emitidas):
    reloj = Reloj()
    medicion = mc.MedicionConciliacion("CONCILIAR_INVENTARIO", reloj=reloj)
    correlacion.fijar("b7-prueba-0001")
    _recorrido(reloj, medicion)
    reloj.avanzar(0.05)  # la clave de idempotencia y el COMMIT
    medicion.marcar("confirmada")
    reloj.avanzar(0.01)
    medicion.emitir()
    ((evento, datos),) = emitidas
    assert evento == mc.EVENTO
    assert set(datos) == CAMPOS
    assert datos["resultado"] == mc.APLICADA
    assert datos["confirmada"] is True
    assert datos["correlacion"] == "b7-prueba-0001"
    assert datos["espera_cerrojo_ms"] == 500
    assert datos["espera_productos_ms"] == 250
    assert datos["espera_bloqueos_ms"] == 750
    # Retenidos desde que se obtienen hasta la confirmacion.
    assert datos["bloqueo_cerrojo_ms"] == 1000  # 0,25 + 0,3 + 0,4 + 0,05
    assert datos["bloqueo_productos_ms"] == 750
    # Desde el inicio del bloque: espera, plan, escritura y COMMIT.
    assert datos["transaccion_ms"] == 1500
    assert datos["total_ms"] == 2710
    assert (datos["lectura_pdf_ms"], datos["almacenamiento_ms"]) == (1000, 200)
    assert (datos["plan_ms"], datos["escritura_ms"]) == (300, 400)
    assert (datos["productos"], datos["movimientos"]) == (279, 12)
    assert datos["conciliacion"] == "CONC-0007"


def test_un_rechazo_registra_el_codigo_y_nunca_el_mensaje(emitidas):
    reloj = Reloj()
    medicion = mc.MedicionConciliacion("CONCILIAR_INVENTARIO", reloj=reloj)
    _recorrido(reloj, medicion)
    error = RecuentoInvalidoError(
        "PLAN_CAMBIADO", "El producto SKU-SECRETO cambio", ["Nombre secreto"]
    )
    reloj.avanzar(0.1)  # hasta la reversion
    medicion.emitir(error=error)
    ((_, datos),) = emitidas
    assert datos["resultado"] == mc.RECHAZADA
    assert datos["codigo"] == "PLAN_CAMBIADO"
    assert datos["confirmada"] is False
    # Retenidos hasta la reversion.
    assert datos["bloqueo_cerrojo_ms"] == 1050
    texto = json.dumps(datos)
    assert "SECRETO" not in texto and "secreto" not in texto


def test_un_error_inesperado_registra_solo_su_clase(emitidas):
    medicion = mc.MedicionConciliacion("CONCILIAR_INVENTARIO")
    medicion.emitir(error=RuntimeError("SKU-SECRETO en el mensaje"))
    ((_, datos),) = emitidas
    assert (datos["resultado"], datos["codigo"]) == (mc.ERROR, "RuntimeError")
    assert "SECRETO" not in json.dumps(datos)


def test_sin_transaccion_es_repetida_y_se_emite_una_sola_vez(emitidas):
    medicion = mc.MedicionConciliacion("CONCILIAR_INVENTARIO")
    medicion.emitir()
    medicion.emitir(resultado=mc.APLICADA)
    ((_, datos),) = emitidas
    assert datos["resultado"] == mc.REPETIDA
    assert datos["transaccion_ms"] is None
    assert datos["espera_bloqueos_ms"] is None


def test_el_resultado_que_fija_el_caso_de_uso(emitidas):
    medicion = mc.MedicionConciliacion("REGISTRAR_CARGA_INICIAL_INVENTARIO")
    medicion.marcar("transaccion_inicio")
    medicion.resultado = mc.YA_REGISTRADA
    medicion.emitir()
    assert emitidas[0][1]["resultado"] == mc.YA_REGISTRADA


def test_una_medicion_que_falla_no_cambia_nada(monkeypatch, emitidas):
    def falla():
        raise RuntimeError("sin contexto")

    monkeypatch.setattr(mc.correlacion, "actual", falla)
    medicion = mc.MedicionConciliacion("CONCILIAR_INVENTARIO")
    medicion.emitir()  # no lanza
    assert emitidas == []
