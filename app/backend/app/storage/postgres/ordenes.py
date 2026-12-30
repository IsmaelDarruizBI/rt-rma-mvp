"""``OrdenReparacionRepository`` sobre PostgreSQL (E4: A1, A2, A3 y A4).

Guardado por agregado sin borrar ni reinsertar (DA-1): ``rma_backend``
no tiene ``DELETE`` y las historias son inmutables por trigger. ``guardar``
compara la Orden que llega con la persistida y emite solo:

- ``INSERT`` de lo nuevo: el alta, los Detalles, sus versiones de
  definicion, decisiones, ajustes y controles, las tomas, ejecuciones e
  insumos utilizados, y los pasos nuevos del historial;
- ``UPDATE`` de lo mutable: la raiz, la recepcion antes de decidir la
  custodia, el estado de Detalles, tomas y ejecuciones en curso.

En cada lista que solo crece, lo ya guardado tiene que ser el principio
de lo que llega. Si no lo es, el comando altero una entrada inmutable, un
error de programacion: ``PersistenciaError``.

Precondicion de ``guardar`` (QA-A2-H1). Una Orden nueva se inserta sin mas.
Una Orden que ya existe solo se guarda si viene de
``obtener_para_modificar`` en esta misma transaccion; si no, se rechaza con
``PersistenciaError``, sin escribir nada, y el comando se revierte. El
contenido no permite distinguir un valor viejo de un cambio legitimo, y
sin instantanea la version se compararia consigo misma: una lectura vieja
pisaria en silencio cualquier campo que no deja historial. Por eso la
Orden entregada lleva una marca de esta transaccion, fuera de sus campos:
no se serializa, no cuenta en la igualdad y pasa a las copias de los
services (``model_copy``). Una Orden reconstruida la pierde y se rechaza.
JSON no exige esto todavia (B4): ahi la red es la seccion critica del caso
de uso.

Concurrencia (DA-2):

- ``obtener_para_modificar`` toma ``FOR NO KEY UPDATE`` sobre la Orden:
  los comandos sobre la misma Orden se serializan, y el segundo lee lo que
  confirmo el primero. ``FOR NO KEY UPDATE`` no choca con el ``FOR KEY
  SHARE`` de las claves foraneas que la referencian.
- ``rma.orden.version`` sube 1 en cada ``guardar`` que cambia algo de la
  Orden (tambien lo que no deja historial, como un check-in o un
  descuento). El ``UPDATE`` final exige la version leida: si no coincide,
  ``ConflictoDeEscrituraError`` y la transaccion se revierte. Guardar la
  misma Orden otra vez no escribe nada ni cambia la version.
- Orden de bloqueo: Orden, Cliente, Documento, Equipo y, en E5, los
  insumos por ``clave`` ascendente (A2-3). Un alta bloquea Cliente,
  Documento y Equipo: su Orden todavia no la ve nadie.

Cada evento del historial necesita la accion del comando
(``acciones.py``, DA-3), que se registra en la misma transaccion.

La marca depende de pydantic: que ``model_copy`` y ``deepcopy`` conserven
``__dict__``, y que ``__eq__`` y la serializacion ignoren lo que no es un
campo, como con un ``cached_property``. Verificado con pydantic 2.13.5; al
actualizarlo, las pruebas ``test_h1_la_marca_*`` dicen si sigue valiendo.

Recepcion, documentos, fotos y salida (A4): las versiones, notas y check-in
de la recepcion, las fotos y los documentos solo crecen, con su ``posicion``
en la lista. ``rma.recepcion`` no se actualiza despues de decidir la
custodia: el check-in posterior va a ``rma.checkin``. Lo que el esquema no
puede representar se rechaza antes de escribir, nunca se pierde.

Finanzas (A3): pagos, devoluciones de dinero y descuentos solo crecen, con
su ``posicion``. Lo unico mutable de un Pago es su anulacion, que se
completa una sola vez (un trigger lo exige). El medio de pago se resuelve
por codigo: uno que no existe en ``rma.medio_pago`` es un error (DA-10).
Las devoluciones y los pasos del historial referencian su Pago por uuid.

Consultas (A5): cada consulta dedicada de E2 es un filtro SQL que trae
las candidatas con su version; las Ordenes se cargan por lote y el
resultado lo decide el mismo predicado que usa JSON, sobre la Orden
cargada. Fuera de un comando, la lectura breve es REPEATABLE READ: un
solo instante. Dentro de un comando (READ COMMITTED) cada consulta ve el
suyo, y una carga son varias (QA-A2-M2). Por eso, en un comando:

- la carga se valida por version: al terminar se releen las versiones de
  las candidatas, y si un comando confirmo en el medio se carga otra vez.
  Alcanza porque todo cambio del agregado sube ``rma.orden.version``
  (DA-2), y la confirmacion de otro comando es atomica. No bloquea a nadie
  ni cambia el aislamiento;
- una Orden que el comando no bloqueo ni escribio se ve en una sola
  version: la primera que leyo (QA-E2-1, ``application/bandejas.py``).
  Cada consulta se evalua sobre esa vista. Las que bloqueo
  (``obtener_para_modificar``) o escribio se leen siempre como estan.

Fuera de un comando, las Ordenes salen en un solo envio y sin revalidar
nada: el instante ya es uno. ``precargar`` trae en dos envios las Ordenes
que un caso de uso va a pedir con varias consultas dedicadas.

Reservas (A6): los movimientos de la Orden solo crecen, con su
``posicion``, en el libro ``rma.movimiento_inventario``; el trigger del libro
aplica el stock. Antes del primer movimiento se bloquean sus insumos por
``clave`` (DI-2), despues de la Orden: el orden de bloqueos de A2-3. Los
movimientos llevan la accion del comando.

Consumos y liberaciones (A7): cierran su RESERVA de origen, que el trigger
verifica. Despues de insertarlos, ``guardar`` verifica el stock que espera
el service (DI-1, ``verificar_stock_esperado``).

DEVOLUCION y DESPERDICIO (DEC-MI-10, antes DI-5) se guardan como los demas;
el trigger del libro valida su origen y sus lotes.

Diseno: ``docs/postgresql/e4-e7-diseno-integrado.md`` (secciones 3 y 4).
"""

import json
from collections.abc import Callable, Collection, Iterator
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel

from app.domain.busqueda_clientes import (
    ClienteEncontrado,
    CriterioInterpretado,
)
from app.domain.equipos import coincide_identificacion
from app.domain.models import (
    Cliente,
    EstadoWorkflow,
    HistorialWorkflow,
    OrdenReparacion,
    TipoMovimientoInsumo,
    VigenciaGarantiaOrigen,
    extiende_con_edicion,
)
from app.domain.models.pagos import Pago
from app.domain.models.recepcion import RecepcionEquipo
from app.domain.models.reparacion import ReparacionDetail
from app.repositories.exceptions import (
    ConflictoDeEscrituraError,
    EntidadPersistidaNoEncontradaError,
    PersistenciaError,
)
from app.repositories.ordenes import movimiento_en

from .acciones import accion_del_comando
from .busqueda_clientes import buscar_clientes
from .catalogos import bloquear_insumos, verificar_stock_esperado
from .consultas import ESCRITURA, LECTURA, Consulta, consulta
from .ejecutor import EjecutorSql
from .ordenes_lectura import (
    FILTRO_ABIERTAS,
    FILTRO_DNI,
    FILTRO_EQUIPO,
    FILTRO_EQUIPO_ID,
    FILTRO_IDENTIFICADOR_PROVISIONAL,
    FILTRO_MOVIMIENTOS,
    FILTRO_PRODUCTO_RT,
    FILTRO_RESERVAS,
    FILTRO_TODAS,
    FILTRO_UNA,
    Instantanea,
    cargar_en_un_envio,
    cargar_ordenes,
    claves_de_fotos,
    versiones_de,
)
from .transaccion import UnidadDeTrabajoPostgres

_INSTANTANEAS = "ordenes.instantaneas"
# Primera version leida de cada Orden no bloqueada, por comando (QA-E2-1).
_LEIDAS = "ordenes.leidas"
# Las Ordenes de ``precargar``, en una lectura de un solo instante.
_PRECARGADAS = "ordenes.precargadas"
# Cargas que un comando que confirma en el medio puede invalidar seguidas.
_INTENTOS_DE_LECTURA = 3
# Los que el libro admite en una Orden (DEC-MI-10 habilito DEVOLUCION y
# DESPERDICIO).
_TIPOS_DE_MOVIMIENTO = frozenset(
    {
        TipoMovimientoInsumo.RESERVA,
        TipoMovimientoInsumo.CONSUMO,
        TipoMovimientoInsumo.LIBERACION_RESERVA,
        # DEC-MI-10.
        TipoMovimientoInsumo.DESPERDICIO,
        TipoMovimientoInsumo.DEVOLUCION,
        # REQ023 (I-03).
        TipoMovimientoInsumo.CONSUMO_POR_CORRECCION,
    }
)
# Atributo de la Orden entregada por ``obtener_para_modificar`` (QA-A2-H1).
_MARCA = "_marca_de_instantanea"
_DOS_DECIMALES = Decimal("0.01")
_TRES_DECIMALES = Decimal("0.001")

# --- Consultas -------------------------------------------------------------

_BLOQUEAR = consulta(
    "ordenes.bloquear",
    "SELECT id, version FROM rma.orden WHERE codigo = %(codigo)s "
    "FOR NO KEY UPDATE",
    modo=ESCRITURA,
)
_SIGUIENTE_NUMERO = consulta(
    "ordenes.siguiente_numero",
    """
    SELECT n.codigo,
           EXISTS (SELECT 1 FROM rma.orden o WHERE o.codigo = n.codigo)
               AS usado
    FROM (
        SELECT rma.formatear_numero_orden(nextval('rma.orden_numero_seq'))
            AS codigo
    ) n
    """,
    modo=ESCRITURA,
)
_EXISTE = consulta(
    "ordenes.existe",
    "SELECT 1 AS existe FROM rma.orden WHERE codigo = %(codigo)s",
    modo=LECTURA,
)

_IDS = {
    tabla: consulta(
        f"ordenes.ids_{tabla}",
        f"SELECT {columna} AS codigo, id FROM rma.{tabla} "
        f"WHERE {columna} = ANY(%(codigos)s)",
        modo=LECTURA,
    )
    for tabla, columna in (
        ("usuario", "codigo"),
        ("tipo_reparacion", "codigo"),
        ("mesa_trabajo", "codigo"),
        ("insumo", "clave"),
        ("modelo_equipo", "codigo"),
        ("orden", "codigo"),
        ("medio_pago", "codigo"),
    )
}
_INSERTAR_VERSION_RECEPCION = consulta(
    "ordenes.insertar_version_recepcion",
    """
    INSERT INTO rma.recepcion_version
        (orden_id, datos, registrado_por, registrado_en, reemplazado_por,
         reemplazado_en, posicion)
    VALUES (%(orden)s, %(datos)s::jsonb, %(registrado_por)s,
            %(registrado_en)s, %(reemplazado_por)s, %(reemplazado_en)s,
            %(posicion)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_NOTA_RECEPCION = consulta(
    "ordenes.insertar_nota_recepcion",
    """
    INSERT INTO rma.recepcion_nota
        (orden_id, texto, interna, usuario_id, registrada_en, posicion)
    VALUES (%(orden)s, %(texto)s, %(interna)s, %(usuario)s, %(fecha)s,
            %(posicion)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_CHECKIN = consulta(
    "ordenes.insertar_checkin",
    """
    INSERT INTO rma.checkin
        (orden_id, realizado, usuario_id, registrado_en, posicion, motivo,
         observaciones, resultado)
    VALUES (%(orden)s, %(realizado)s, %(usuario)s, %(fecha)s, %(posicion)s,
            %(motivo)s, %(observaciones)s, %(resultado)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_FOTO = consulta(
    "ordenes.insertar_foto",
    """
    INSERT INTO rma.foto
        (codigo, orden_id, objeto_clave, tipo_contenido, tamano_bytes,
         nombre_original, usuario_id, registrada_en, posicion)
    VALUES (%(codigo)s, %(orden)s, %(objeto)s, %(tipo)s, %(tamano)s,
            %(nombre)s, %(usuario)s, %(fecha)s, %(posicion)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_DOCUMENTO_EMITIDO = consulta(
    "ordenes.insertar_documento_emitido",
    """
    INSERT INTO rma.documento_emitido
        (codigo, orden_id, tipo, version, emitido_en, usuario_id, motivo,
         reemplaza_a, contenido, posicion, texto_legal_id)
    VALUES (%(codigo)s, %(orden)s, %(tipo)s, %(version)s, %(fecha)s,
            %(usuario)s, %(motivo)s, %(reemplaza)s, %(contenido)s::jsonb,
            %(posicion)s,
            (SELECT id FROM rma.texto_legal
              WHERE tipo = %(texto_tipo)s AND version = %(texto_version)s))
    RETURNING id
    """,
    modo=ESCRITURA,
)
_INSERTAR_SALIDA = consulta(
    "ordenes.insertar_salida",
    """
    INSERT INTO rma.salida
        (orden_id, tipo, entregado_por, retira_nombre,
         retira_identificacion, retira_telefono, retira_vinculo,
         registrada_en, observaciones)
    VALUES (%(orden)s, %(tipo)s, %(entregado_por)s, %(recibido_por)s,
            %(identificacion)s, %(telefono)s, %(vinculo)s, %(fecha)s,
            %(observaciones)s)
    """,
    modo=ESCRITURA,
)
# DEC-AJ-09: quien retiro, en ``rma.salida.retira_vinculo``. Sin el dato
# (salidas anteriores, devoluciones) queda vacio.
_VINCULO_DE_RETIRO = {False: "TITULAR", True: "TERCERO"}
_INSERTAR_PAGO = consulta(
    "ordenes.insertar_pago",
    """
    INSERT INTO rma.pago
        (codigo, orden_id, monto, tipo_pago, medio_pago_id, referencia,
         usuario_id, registrado_en, anulado_por, anulado_en,
         anulacion_motivo, operacion_id, posicion, recargo_porcentaje,
         recargo_importe, recargo_distribucion)
    VALUES (%(codigo)s, %(orden)s, %(monto)s, %(tipo)s, %(medio)s,
            %(referencia)s, %(usuario)s, %(fecha)s, %(anulado_por)s,
            %(anulado_en)s, %(anulacion_motivo)s, %(operacion)s,
            %(posicion)s, %(recargo_porcentaje)s, %(recargo_importe)s,
            %(recargo_distribucion)s::jsonb)
    RETURNING id
    """,
    modo=ESCRITURA,
)
_ANULAR_PAGO = consulta(
    "ordenes.anular_pago",
    """
    UPDATE rma.pago SET anulado_por = %(anulado_por)s,
        anulado_en = %(anulado_en)s, anulacion_motivo = %(anulacion_motivo)s
    WHERE id = %(id)s
    """,
    modo=ESCRITURA,
)
_INSERTAR_DEVOLUCION_DINERO = consulta(
    "ordenes.insertar_devolucion_dinero",
    """
    INSERT INTO rma.devolucion_dinero
        (codigo, orden_id, pago_id, monto, medio_pago_id, motivo,
         referencia, usuario_id, registrada_en, operacion_id, posicion,
         recargo_importe)
    VALUES (%(codigo)s, %(orden)s, %(pago)s, %(monto)s, %(medio)s,
            %(motivo)s, %(referencia)s, %(usuario)s, %(fecha)s,
            %(operacion)s, %(posicion)s, %(recargo_importe)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_CORRECCION_EQUIPO = consulta(
    "ordenes.insertar_correccion_equipo",
    """
    INSERT INTO rma.correccion_vinculo_equipo
        (orden_id, equipo_anterior_codigo, equipo_nuevo_codigo, motivo,
         usuario_id, registrado_en, posicion)
    VALUES (%(orden)s, %(anterior)s, %(nuevo)s, %(motivo)s, %(usuario)s,
            %(fecha)s, %(posicion)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_EDICION = consulta(
    "ordenes.insertar_edicion_administrativa",
    """
    INSERT INTO rma.edicion_administrativa
        (codigo, orden_id, usuario_id, rol, motivo, version_anterior,
         version_nueva, cambios, referencias, registrada_en, posicion)
    VALUES (%(codigo)s, %(orden)s, %(usuario)s, %(rol)s, %(motivo)s,
            %(version_anterior)s, %(version_nueva)s, %(cambios)s::jsonb,
            %(referencias)s::jsonb, %(fecha)s, %(posicion)s)
    RETURNING id
    """,
    modo=ESCRITURA,
)
# REQ025 (DEC-AJ-101): antes de actualizar la raiz, que cambia el origen
# (``rma.orden_origen_validar`` exige la fila en la misma transaccion).
_INSERTAR_RECLASIFICACION = consulta(
    "ordenes.insertar_reclasificacion",
    """
    INSERT INTO rma.reclasificacion_orden
        (codigo, orden_id, origen_anterior, origen_nuevo, usuario_id, motivo,
         detalles_cancelados, es_garantia, registrada_en)
    VALUES (%(codigo)s, %(orden)s, %(origen_anterior)s, %(origen_nuevo)s,
            %(usuario)s, %(motivo)s, %(detalles)s::jsonb, %(es_garantia)s,
            %(fecha)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_CORRECCION_ENTREGA = consulta(
    "ordenes.insertar_correccion_entrega",
    """
    INSERT INTO rma.correccion_entrega
        (codigo, orden_id, edicion_id, fecha_efectiva, recibido_por,
         identificacion_receptor, telefono_receptor, retira_otra_persona,
         observaciones, motivo, usuario_id, registrada_en, posicion)
    VALUES (%(codigo)s, %(orden)s, %(edicion)s, %(fecha_efectiva)s,
            %(recibido_por)s, %(identificacion)s, %(telefono)s,
            %(otra_persona)s, %(observaciones)s, %(motivo)s, %(usuario)s,
            %(fecha)s, %(posicion)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_CHECKLIST = consulta(
    "ordenes.insertar_checklist",
    """
    INSERT INTO rma.checklist_registro
        (orden_id, posicion, tipo_equipo_codigo, tipo_equipo_nombre,
         respuestas, sin_registrar, usuario_id, registrado_en, motivo)
    VALUES (%(orden)s, %(posicion)s, %(tipo)s, %(nombre)s,
            %(respuestas)s::jsonb, %(sin_registrar)s, %(usuario)s, %(fecha)s,
            %(motivo)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_CONFIRMACION_FALTANTE = consulta(
    "ordenes.insertar_confirmacion_faltante",
    """
    INSERT INTO rma.informacion_faltante_confirmacion
        (orden_id, posicion, faltantes, usuario_id, registrado_en)
    VALUES (%(orden)s, %(posicion)s, %(faltantes)s, %(usuario)s, %(fecha)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_COMUNICACION = consulta(
    "ordenes.insertar_comunicacion",
    """
    INSERT INTO rma.comunicacion_cliente
        (orden_id, codigo, plantilla_codigo, finalidad, canal, destinatario,
         mensaje, usuario_id, registrado_en, posicion)
    VALUES (%(orden)s, %(codigo)s, %(plantilla)s, %(finalidad)s, %(canal)s,
            %(destinatario)s, %(mensaje)s, %(usuario)s, %(fecha)s,
            %(posicion)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_CONFIRMACION_COMUNICACION = consulta(
    "ordenes.insertar_confirmacion_comunicacion",
    """
    INSERT INTO rma.comunicacion_confirmacion
        (comunicacion_id, enviado, nota, usuario_id, confirmado_en)
    SELECT c.id, %(enviado)s, %(nota)s, %(usuario)s, %(fecha)s
      FROM rma.comunicacion_cliente c
     WHERE c.orden_id = %(orden)s AND c.codigo = %(codigo)s
    """,
    modo=ESCRITURA,
)
_INSERTAR_SEGUIMIENTO_RETIRO = consulta(
    "ordenes.insertar_seguimiento_retiro",
    """
    INSERT INTO rma.seguimiento_retiro
        (orden_id, nota, canal, usuario_id, registrado_en, posicion)
    VALUES (%(orden)s, %(nota)s, %(canal)s, %(usuario)s, %(fecha)s,
            %(posicion)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_DESCUENTO = consulta(
    "ordenes.insertar_descuento",
    """
    INSERT INTO rma.descuento
        (orden_id, tipo, valor, motivo, usuario_id, registrado_en, posicion,
         clase, detalle_id, codigo, precio_original, importe_aplicado,
         precio_final, corrige_a, revertido_por, revertido_en,
         reversion_motivo)
    VALUES (%(orden)s, %(tipo)s, %(valor)s, %(motivo)s, %(usuario)s,
            %(fecha)s, %(posicion)s, %(clase)s, %(detalle)s, %(codigo)s,
            %(precio_original)s, %(importe_aplicado)s, %(precio_final)s,
            %(corrige_a)s, %(revertido_por)s, %(revertido_en)s,
            %(reversion_motivo)s)
    RETURNING id
    """,
    modo=ESCRITURA,
)
# DEC-AJ-10: un registro guardado se identifica por su codigo o, si es
# anterior a DEC-AJ-10, por su id.
_ID_DESCUENTO = consulta(
    "ordenes.id_descuento",
    """
    SELECT id FROM rma.descuento
    WHERE orden_id = %(orden)s AND coalesce(codigo, id::text) = %(codigo)s
    """,
    modo=ESCRITURA,
)
_REVERTIR_DESCUENTO = consulta(
    "ordenes.revertir_descuento",
    """
    UPDATE rma.descuento SET revertido_por = %(revertido_por)s,
        revertido_en = %(revertido_en)s,
        reversion_motivo = %(reversion_motivo)s
    WHERE id = %(id)s
    """,
    modo=ESCRITURA,
)
_INSERTAR_RECALCULO_AJUSTE = consulta(
    "ordenes.insertar_recalculo_ajuste",
    """
    INSERT INTO rma.descuento_recalculo
        (orden_id, descuento_id, causa, detalle_id, precio_anterior,
         precio_nuevo, importe_anterior, importe_nuevo, usuario_id,
         registrado_en, posicion)
    VALUES (%(orden)s, %(descuento)s, %(causa)s, %(detalle)s,
            %(precio_anterior)s, %(precio_nuevo)s, %(importe_anterior)s,
            %(importe_nuevo)s, %(usuario)s, %(fecha)s, %(posicion)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_MOVIMIENTO = consulta(
    "ordenes.insertar_movimiento",
    """
    INSERT INTO rma.movimiento_inventario
        (codigo, tipo, insumo_id, cantidad, orden_id, detalle_id,
         ejecucion_id, movimiento_origen_id, observacion, usuario_id,
         accion_id, registrado_en, posicion, lote_id)
    VALUES (%(codigo)s, %(tipo)s, %(insumo)s, %(cantidad)s, %(orden)s,
            %(detalle)s, %(ejecucion)s, %(origen)s, %(observacion)s,
            %(usuario)s, %(accion)s, %(fecha)s, %(posicion)s,
            (SELECT id FROM rma.lote_insumo WHERE codigo = %(lote)s))
    RETURNING id
    """,
    modo=ESCRITURA,
)
_DETALLE_DE_ORDEN = consulta(
    "ordenes.detalle_de_orden",
    "SELECT id FROM rma.detalle "
    "WHERE orden_id = %(orden)s AND codigo = %(codigo)s",
    modo=LECTURA,
)
_TIPO_DNI = consulta(
    "ordenes.tipo_dni",
    "SELECT id, exige_unicidad FROM rma.tipo_documento WHERE codigo = 'DNI'",
    modo=LECTURA,
)
# VAL-38: los Clientes registrados con ese DNI vigente, tengan o no
# Ordenes (la inicializacion de UAT 1 conserva Clientes sin Ordenes).
_CLIENTES_POR_DNI = consulta(
    "ordenes.clientes_por_dni",
    """
    SELECT c.codigo, c.nombre, coalesce(c.telefono, '') AS telefono, c.email,
           d.numero_normalizado
      FROM rma.cliente c
      JOIN rma.documento_cliente d ON d.cliente_id = c.id
      JOIN rma.tipo_documento t ON t.id = d.tipo_documento_id
     WHERE t.codigo = 'DNI' AND d.vigente_hasta IS NULL
       AND d.numero_normalizado = %(dni)s
     ORDER BY c.codigo
    """,
    modo=LECTURA,
)
_CLIENTE_REGISTRADO = consulta(
    "ordenes.cliente_registrado",
    """
    SELECT c.codigo, c.nombre, coalesce(c.telefono, '') AS telefono, c.email,
           d.numero_normalizado
      FROM rma.cliente c
      LEFT JOIN rma.documento_cliente d
        ON d.cliente_id = c.id AND d.vigente_hasta IS NULL
       AND d.tipo_documento_id =
           (SELECT id FROM rma.tipo_documento WHERE codigo = 'DNI')
     WHERE c.codigo = %(codigo)s
    """,
    modo=LECTURA,
)
_IDS_DE_EVENTO = consulta(
    "ordenes.ids_de_evento",
    """
    SELECT o.id AS orden,
           (SELECT id FROM rma.usuario WHERE codigo = %(usuario)s) AS usuario
      FROM rma.orden o WHERE o.codigo = %(orden)s
    """,
    modo=ESCRITURA,
)
_EQUIVALENCIAS = consulta(
    "ordenes.equivalencias",
    """
    SELECT tipo_referencia, referencia_id, accion, tipo_evento_id
    FROM rma.equivalencia_historial
    WHERE referencia_id = ANY(%(referencias)s)
    """,
    modo=LECTURA,
)

_CLIENTE = consulta(
    "ordenes.cliente",
    "SELECT id, nombre, telefono, email FROM rma.cliente "
    "WHERE codigo = %(codigo)s FOR UPDATE",
    modo=ESCRITURA,
)
_INSERTAR_CLIENTE = consulta(
    "ordenes.insertar_cliente",
    """
    INSERT INTO rma.cliente (codigo, nombre, telefono, email)
    VALUES (%(codigo)s, %(nombre)s, %(telefono)s, %(email)s)
    ON CONFLICT (codigo) DO NOTHING
    RETURNING id
    """,
    modo=ESCRITURA,
)
_ACTUALIZAR_CLIENTE = consulta(
    "ordenes.actualizar_cliente",
    "UPDATE rma.cliente SET nombre = %(nombre)s, telefono = %(telefono)s, "
    "email = %(email)s WHERE id = %(id)s",
    modo=ESCRITURA,
)
_DOCUMENTO_VIGENTE = consulta(
    "ordenes.documento_vigente",
    """
    SELECT id, numero_normalizado FROM rma.documento_cliente
    WHERE cliente_id = %(cliente)s AND tipo_documento_id = %(tipo)s
      AND vigente_hasta IS NULL
    FOR UPDATE
    """,
    modo=ESCRITURA,
)
_CERRAR_DOCUMENTO = consulta(
    "ordenes.cerrar_documento",
    "UPDATE rma.documento_cliente SET vigente_hasta = now() WHERE id = %(id)s",
    modo=ESCRITURA,
)
_INSERTAR_DOCUMENTO = consulta(
    "ordenes.insertar_documento",
    """
    INSERT INTO rma.documento_cliente
        (cliente_id, tipo_documento_id, exige_unicidad, numero_ingresado,
         numero_normalizado)
    VALUES (%(cliente)s, %(tipo)s, %(exige)s, %(numero)s, %(numero)s)
    """,
    modo=ESCRITURA,
)
_EQUIPO = consulta(
    "ordenes.equipo",
    "SELECT id, imei, numero_serie, modelo_equipo_id, capacidad_texto, color, "
    "identificador_provisional "
    "FROM rma.equipo WHERE codigo = %(codigo)s FOR UPDATE",
    modo=ESCRITURA,
)
_INSERTAR_EQUIPO = consulta(
    "ordenes.insertar_equipo",
    """
    INSERT INTO rma.equipo
        (codigo, imei, numero_serie, modelo_equipo_id, capacidad_texto, color,
         identificador_provisional)
    VALUES (%(codigo)s, %(imei)s, %(numero_serie)s, %(modelo)s,
            %(capacidad)s, %(color)s, %(identificador_provisional)s)
    ON CONFLICT (codigo) DO NOTHING
    RETURNING id
    """,
    modo=ESCRITURA,
)
# VAL-01: el identificador provisional, una vez asignado, no cambia (el
# trigger de la base lo protege): ``coalesce`` conserva el que ya tiene.
_ACTUALIZAR_EQUIPO = consulta(
    "ordenes.actualizar_equipo",
    """
    UPDATE rma.equipo SET imei = %(imei)s, numero_serie = %(numero_serie)s,
        modelo_equipo_id = %(modelo)s, capacidad_texto = %(capacidad)s,
        color = %(color)s,
        identificador_provisional = coalesce(
            identificador_provisional, %(identificador_provisional)s)
    WHERE id = %(id)s
    """,
    modo=ESCRITURA,
)

_COLUMNAS_RAIZ = (
    "estado_workflow",
    "posicion_proceso",
    "prioridad",
    "referencia_rt",
    "cliente_id",
    "equipo_id",
    "cliente_tipo_persona",
    "cliente_nombre",
    "cliente_documento_tipo",
    "cliente_documento_numero",
    "cliente_telefono",
    "cliente_email",
    "equipo_modelo_equipo_id",
    "equipo_marca",
    "equipo_modelo",
    "equipo_variante",
    "equipo_capacidad_texto",
    "equipo_color",
    "equipo_imei",
    "equipo_numero_serie",
    "equipo_tipo_producto_id",
    "falla_reportada",
    "comprobante_recepcion_generado_en",
    "comprobante_final_generado_en",
    "garantia_generada_en",
    "actualizado_en",
    "es_garantia",
)
_INSERTAR_ORDEN = consulta(
    "ordenes.insertar",
    """
    INSERT INTO rma.orden
        (codigo, origen, orden_origen_id, creada_en, estado_workflow,
         posicion_proceso, prioridad, referencia_rt, cliente_id, equipo_id,
         cliente_tipo_persona, cliente_nombre, cliente_documento_tipo,
         cliente_documento_numero, cliente_telefono, cliente_email,
         equipo_modelo_equipo_id, equipo_marca, equipo_modelo,
         equipo_variante, equipo_capacidad_texto, equipo_color, equipo_imei,
         equipo_numero_serie, equipo_tipo_producto_id, falla_reportada,
         comprobante_recepcion_generado_en, comprobante_final_generado_en,
         garantia_generada_en, actualizado_en, producto_rt_id,
         modelo_garantia, garantia_dias_ok, garantia_dias_no_ok,
         garantia_dias_sugeridos, garantia_dias, garantia_vence_referencia,
         es_garantia)
    VALUES
        (%(codigo)s, %(origen)s, %(orden_origen_id)s, %(creada_en)s,
         %(estado_workflow)s, %(posicion_proceso)s, %(prioridad)s,
         %(referencia_rt)s, %(cliente_id)s, %(equipo_id)s,
         %(cliente_tipo_persona)s, %(cliente_nombre)s,
         %(cliente_documento_tipo)s, %(cliente_documento_numero)s,
         %(cliente_telefono)s, %(cliente_email)s,
         %(equipo_modelo_equipo_id)s, %(equipo_marca)s, %(equipo_modelo)s,
         %(equipo_variante)s, %(equipo_capacidad_texto)s, %(equipo_color)s,
         %(equipo_imei)s, %(equipo_numero_serie)s,
         %(equipo_tipo_producto_id)s, %(falla_reportada)s,
         %(comprobante_recepcion_generado_en)s,
         %(comprobante_final_generado_en)s, %(garantia_generada_en)s,
         %(actualizado_en)s, %(producto_rt_id)s, %(modelo_garantia)s,
         %(garantia_dias_ok)s, %(garantia_dias_no_ok)s,
         %(garantia_dias_sugeridos)s, %(garantia_dias)s,
         %(garantia_vence_referencia)s, %(es_garantia)s)
    RETURNING id, version
    """,
    modo=ESCRITURA,
)
# REQ023: ``coalesce`` en cerrada_en: una edicion administrativa de una
# Orden cerrada no mueve el cierre.
_ACTUALIZAR_ORDEN = consulta(
    "ordenes.actualizar",
    """
    UPDATE rma.orden SET
        origen = %(origen)s,
        es_garantia = %(es_garantia)s,
        estado_workflow = %(estado_workflow)s,
        posicion_proceso = %(posicion_proceso)s,
        prioridad = %(prioridad)s, referencia_rt = %(referencia_rt)s,
        cliente_id = %(cliente_id)s, equipo_id = %(equipo_id)s,
        cliente_tipo_persona = %(cliente_tipo_persona)s,
        cliente_nombre = %(cliente_nombre)s,
        cliente_documento_tipo = %(cliente_documento_tipo)s,
        cliente_documento_numero = %(cliente_documento_numero)s,
        cliente_telefono = %(cliente_telefono)s,
        cliente_email = %(cliente_email)s,
        equipo_modelo_equipo_id = %(equipo_modelo_equipo_id)s,
        equipo_marca = %(equipo_marca)s, equipo_modelo = %(equipo_modelo)s,
        equipo_variante = %(equipo_variante)s,
        equipo_capacidad_texto = %(equipo_capacidad_texto)s,
        equipo_color = %(equipo_color)s, equipo_imei = %(equipo_imei)s,
        equipo_numero_serie = %(equipo_numero_serie)s,
        equipo_tipo_producto_id = %(equipo_tipo_producto_id)s,
        falla_reportada = %(falla_reportada)s,
        comprobante_recepcion_generado_en =
            %(comprobante_recepcion_generado_en)s,
        comprobante_final_generado_en = %(comprobante_final_generado_en)s,
        garantia_generada_en = %(garantia_generada_en)s,
        garantia_dias_ok = %(garantia_dias_ok)s,
        garantia_dias_no_ok = %(garantia_dias_no_ok)s,
        garantia_dias_sugeridos = %(garantia_dias_sugeridos)s,
        garantia_dias = %(garantia_dias)s,
        garantia_vence_referencia = %(garantia_vence_referencia)s,
        actualizado_en = %(actualizado_en)s,
        cerrada_en = coalesce(cerrada_en, %(cerrada_en)s),
        version = version + 1
    WHERE id = %(id)s AND version = %(version)s
    RETURNING version
    """,
    modo=ESCRITURA,
)
_INSERTAR_DETALLE_ORIGEN = consulta(
    "ordenes.insertar_detalle_origen",
    """
    INSERT INTO rma.orden_detalle_origen
        (orden_id, orden_origen_id, detalle_id, posicion, garantia_dias,
         garantia_vence, garantia_vigente, excepcion_por, excepcion_en,
         excepcion_motivo)
    VALUES (%(orden)s, %(origen)s, %(detalle)s, %(posicion)s,
            %(garantia_dias)s, %(garantia_vence)s, %(garantia_vigente)s,
            %(excepcion_por)s, %(excepcion_en)s, %(excepcion_motivo)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_RECEPCION = consulta(
    "ordenes.insertar_recepcion",
    """
    INSERT INTO rma.recepcion
        (orden_id, registro, estado_fisico, accesorios, observaciones,
         notas_internas, checkin_ingreso, registrado_por, registrado_en,
         confirmada_por, confirmada_en, confirmacion_observaciones,
         no_recibido_por, no_recibido_en, no_recibido_motivo,
         observaciones_unificadas, trabajo_solicitado,
         funcionalidades_verificadas, observaciones_verificacion,
         imei_no_disponible)
    VALUES
        (%(orden)s, %(registro)s, %(estado_fisico)s, %(accesorios)s,
         %(observaciones)s, %(notas_internas)s, %(checkin)s,
         %(registrado_por)s, %(registrado_en)s, %(confirmada_por)s,
         %(confirmada_en)s, %(confirmacion_observaciones)s,
         %(no_recibido_por)s, %(no_recibido_en)s, %(no_recibido_motivo)s,
         %(observaciones_unificadas)s, %(trabajo_solicitado)s,
         %(funcionalidades_verificadas)s, %(observaciones_verificacion)s,
         %(imei_no_disponible)s)
    """,
    modo=ESCRITURA,
)
_ACTUALIZAR_RECEPCION = consulta(
    "ordenes.actualizar_recepcion",
    """
    UPDATE rma.recepcion SET
        registro = %(registro)s, estado_fisico = %(estado_fisico)s,
        accesorios = %(accesorios)s, observaciones = %(observaciones)s,
        notas_internas = %(notas_internas)s, checkin_ingreso = %(checkin)s,
        registrado_por = %(registrado_por)s,
        registrado_en = %(registrado_en)s,
        confirmada_por = %(confirmada_por)s,
        confirmada_en = %(confirmada_en)s,
        confirmacion_observaciones = %(confirmacion_observaciones)s,
        no_recibido_por = %(no_recibido_por)s,
        no_recibido_en = %(no_recibido_en)s,
        no_recibido_motivo = %(no_recibido_motivo)s,
        observaciones_unificadas = %(observaciones_unificadas)s,
        trabajo_solicitado = %(trabajo_solicitado)s,
        funcionalidades_verificadas = %(funcionalidades_verificadas)s,
        observaciones_verificacion = %(observaciones_verificacion)s,
        imei_no_disponible = %(imei_no_disponible)s
    WHERE orden_id = %(orden)s
    """,
    modo=ESCRITURA,
)
_INSERTAR_DETALLE = consulta(
    "ordenes.insertar_detalle",
    """
    INSERT INTO rma.detalle
        (orden_id, codigo, estado, condicion, control_estado,
         control_usuario_id, control_en, control_observaciones,
         garantia_dias, garantia_dias_sugerida, detalle_origen_id,
         observaciones, cancelacion_origen, cancelacion_motivo,
         cancelado_por, cancelado_en, desistimiento_solicitado_por,
         desistimiento_solicitado_en, desistimiento_motivo,
         desistimiento_canal, origen_diagnostico, garantia_con_checkin,
         garantia_sin_checkin, politica_garantia_rma,
         registrado_por_correccion)
    VALUES
        (%(orden)s, %(codigo)s, %(estado)s, %(condicion)s,
         %(control_estado)s, %(control_usuario_id)s, %(control_en)s,
         %(control_observaciones)s, %(garantia_dias)s,
         %(garantia_dias_sugerida)s, %(detalle_origen_id)s,
         %(observaciones)s, %(cancelacion_origen)s, %(cancelacion_motivo)s,
         %(cancelado_por)s, %(cancelado_en)s,
         %(desistimiento_solicitado_por)s, %(desistimiento_solicitado_en)s,
         %(desistimiento_motivo)s, %(desistimiento_canal)s,
         %(origen_diagnostico)s, %(garantia_con_checkin)s,
         %(garantia_sin_checkin)s, %(politica_garantia_rma)s,
         %(registrado_por_correccion)s)
    RETURNING id
    """,
    modo=ESCRITURA,
)
_ACTUALIZAR_DETALLE = consulta(
    "ordenes.actualizar_detalle",
    """
    UPDATE rma.detalle SET
        estado = %(estado)s, condicion = %(condicion)s,
        control_estado = %(control_estado)s,
        control_usuario_id = %(control_usuario_id)s,
        control_en = %(control_en)s,
        control_observaciones = %(control_observaciones)s,
        garantia_dias = %(garantia_dias)s,
        garantia_dias_sugerida = %(garantia_dias_sugerida)s,
        detalle_origen_id = %(detalle_origen_id)s,
        observaciones = %(observaciones)s,
        cancelacion_origen = %(cancelacion_origen)s,
        cancelacion_motivo = %(cancelacion_motivo)s,
        cancelado_por = %(cancelado_por)s, cancelado_en = %(cancelado_en)s,
        desistimiento_solicitado_por = %(desistimiento_solicitado_por)s,
        desistimiento_solicitado_en = %(desistimiento_solicitado_en)s,
        desistimiento_motivo = %(desistimiento_motivo)s,
        desistimiento_canal = %(desistimiento_canal)s,
        origen_diagnostico = %(origen_diagnostico)s,
        garantia_con_checkin = %(garantia_con_checkin)s,
        garantia_sin_checkin = %(garantia_sin_checkin)s,
        politica_garantia_rma = %(politica_garantia_rma)s
    WHERE id = %(id)s
    """,
    modo=ESCRITURA,
)
_INSERTAR_VERSION = consulta(
    "ordenes.insertar_version",
    """
    INSERT INTO rma.detalle_version
        (detalle_id, numero, tipo_reparacion_id, descripcion, precio,
         puntaje, garantia_dias, definida_por, definida_en,
         garantia_dias_reemplazada, reemplaza_a, nombre_trabajo,
         modelo_equipo_id, origen_precio, precio_motivo,
         precio_definido_por, precio_definido_en, solo_precio)
    VALUES
        (%(detalle)s, %(numero)s, %(tipo)s, %(descripcion)s, %(precio)s,
         %(puntaje)s, %(garantia_dias)s, %(definida_por)s, %(definida_en)s,
         %(garantia_dias_reemplazada)s, %(reemplaza_a)s, %(nombre_trabajo)s,
         %(modelo_equipo)s, %(origen_precio)s, %(precio_motivo)s,
         %(precio_definido_por)s, %(precio_definido_en)s, %(solo_precio)s)
    RETURNING id
    """,
    modo=ESCRITURA,
)
_INSERTAR_DECISION = consulta(
    "ordenes.insertar_decision",
    """
    INSERT INTO rma.decision_cliente
        (detalle_version_id, resultado, canal, usuario_id, registrada_en,
         observaciones, posicion, origen)
    VALUES (%(version)s, %(resultado)s, %(canal)s, %(usuario)s,
            %(fecha)s, %(observaciones)s, %(posicion)s, %(origen)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_AJUSTE = consulta(
    "ordenes.insertar_ajuste",
    """
    INSERT INTO rma.ajuste_garantia
        (detalle_id, dias_anteriores, dias_nuevos, motivo, usuario_id,
         registrado_en, posicion)
    VALUES (%(detalle)s, %(dias_anteriores)s, %(dias_nuevos)s, %(motivo)s,
            %(usuario)s, %(fecha)s, %(posicion)s)
    """,
    modo=ESCRITURA,
)
# DEC-AJ-93 (D-G7): ajustes de la garantia de la Orden (append-only).
_INSERTAR_AJUSTE_ORDEN = consulta(
    "ordenes.insertar_ajuste_garantia_orden",
    """
    INSERT INTO rma.ajuste_garantia_orden
        (orden_id, dias_anteriores, dias_nuevos, motivo, usuario_id,
         registrado_en, posicion)
    VALUES (%(orden)s, %(dias_anteriores)s, %(dias_nuevos)s, %(motivo)s,
            %(usuario)s, %(fecha)s, %(posicion)s)
    """,
    modo=ESCRITURA,
)
# DEC-AJ-14: la pieza elegida de cada requisito (append-only). El trigger
# exige la categoria del requisito y la cadena lineal de reemplazos.
_INSERTAR_PIEZA = consulta(
    "ordenes.insertar_pieza",
    """
    INSERT INTO rma.detalle_pieza
        (codigo, detalle_id, posicion, requisito_id, adicional,
         tipo_reparacion_id, categoria_id, cantidad, insumo_id, causa,
         compatibilidad_no_verificada, fuera_de_compatibilidad,
         modelo_equipo_id, motivo, elegida_por, elegida_en, reemplaza_a)
    VALUES (%(codigo)s, %(detalle)s, %(posicion)s, %(requisito)s::uuid,
            %(adicional)s, %(tipo)s,
            (SELECT id FROM rma.categoria_insumo
              WHERE codigo = %(categoria)s),
            %(cantidad)s, %(insumo)s, %(causa)s, %(no_verificada)s,
            %(fuera)s, %(modelo)s, %(motivo)s, %(usuario)s, %(fecha)s,
            (SELECT id FROM rma.detalle_pieza WHERE codigo = %(reemplaza)s))
    """,
    modo=ESCRITURA,
)
_INSERTAR_EVALUACION = consulta(
    "ordenes.insertar_evaluacion",
    """
    INSERT INTO rma.evaluacion_tecnica
        (detalle_id, version_definicion, resultado, usuario_id,
         registrado_en, observaciones, posicion)
    VALUES (%(detalle)s, %(version)s, %(resultado)s, %(usuario)s,
            %(fecha)s, %(observaciones)s, %(posicion)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_CONTROL = consulta(
    "ordenes.insertar_control",
    """
    INSERT INTO rma.control_tecnico
        (detalle_id, ejecucion_id, resultado, usuario_id, registrado_en,
         observaciones, posicion)
    VALUES (%(detalle)s, %(ejecucion)s, %(resultado)s, %(usuario)s,
            %(fecha)s, %(observaciones)s, %(posicion)s)
    """,
    modo=ESCRITURA,
)
_INSERTAR_TOMA = consulta(
    "ordenes.insertar_toma",
    """
    INSERT INTO rma.toma
        (codigo, orden_id, usuario_id, mesa_trabajo_id, estado, inicio, fin,
         liberada_por, motivo_liberacion, posicion)
    VALUES (%(codigo)s, %(orden)s, %(usuario)s, %(mesa)s, %(estado)s,
            %(inicio)s, %(fin)s, %(liberada_por)s, %(motivo)s, %(posicion)s)
    RETURNING id
    """,
    modo=ESCRITURA,
)
_ACTUALIZAR_TOMA = consulta(
    "ordenes.actualizar_toma",
    """
    UPDATE rma.toma SET estado = %(estado)s, fin = %(fin)s,
        liberada_por = %(liberada_por)s, motivo_liberacion = %(motivo)s
    WHERE id = %(id)s
    """,
    modo=ESCRITURA,
)
_INSERTAR_EJECUCION = consulta(
    "ordenes.insertar_ejecucion",
    """
    INSERT INTO rma.ejecucion
        (codigo, orden_id, detalle_id, detalle_version_id, toma_id,
         usuario_id, estado, inicio, fin, observaciones, motivo_interrupcion,
         motivo_redefinicion, posicion, estado_trabajo, reversible)
    VALUES (%(codigo)s, %(orden)s, %(detalle)s, %(version)s, %(toma)s,
            %(usuario)s, %(estado)s, %(inicio)s, %(fin)s, %(observaciones)s,
            %(motivo_interrupcion)s, %(motivo_redefinicion)s, %(posicion)s,
            %(estado_trabajo)s, %(reversible)s)
    RETURNING id
    """,
    modo=ESCRITURA,
)
_ACTUALIZAR_EJECUCION = consulta(
    "ordenes.actualizar_ejecucion",
    """
    UPDATE rma.ejecucion SET estado = %(estado)s, fin = %(fin)s,
        observaciones = %(observaciones)s,
        motivo_interrupcion = %(motivo_interrupcion)s,
        motivo_redefinicion = %(motivo_redefinicion)s,
        estado_trabajo = %(estado_trabajo)s, reversible = %(reversible)s
    WHERE id = %(id)s
    """,
    modo=ESCRITURA,
)
_INSERTAR_INSUMO_UTILIZADO = consulta(
    "ordenes.insertar_insumo_utilizado",
    """
    INSERT INTO rma.ejecucion_insumo
        (ejecucion_id, insumo_id, cantidad_utilizada, posicion,
         desperdicio, lote_id)
    VALUES (%(ejecucion)s, %(insumo)s, %(cantidad)s, %(posicion)s,
            %(desperdicio)s,
            (SELECT id FROM rma.lote_insumo WHERE codigo = %(lote)s))
    """,
    modo=ESCRITURA,
)
_INSERTAR_EVENTO = consulta(
    "ordenes.insertar_evento",
    """
    INSERT INTO rma.evento_negocio
        (orden_id, tipo_evento_id, accion_id, ocurrido_en, responsable_tipo,
         usuario_id, rol_codigo, detalle_id, ejecucion_id, pago_id,
         observacion, historial_tipo_referencia, historial_referencia_id,
         historial_accion)
    VALUES (%(orden)s, %(tipo_evento)s, %(accion)s, %(fecha)s,
            %(responsable)s, %(usuario)s, %(rol)s, %(detalle)s,
            %(ejecucion)s, %(pago)s, %(observacion)s, %(tipo_referencia)s,
            %(referencia_id)s, %(accion_historial)s)
    """,
    modo=ESCRITURA,
)


# --- Repository -----------------------------------------------------------


class PostgresOrdenReparacionRepository:
    """Implementa ``OrdenReparacionRepository`` sobre la base (A1 y A2)."""

    def __init__(self, unidad: UnidadDeTrabajoPostgres) -> None:
        self._unidad = unidad

    def obtener(self, orden_id: str) -> OrdenReparacion:
        cargadas = self._leer(
            FILTRO_UNA,
            {"codigo": orden_id},
            lambda o: o.id == orden_id,
            codigos=[orden_id],
        )
        if not cargadas:
            raise EntidadPersistidaNoEncontradaError(
                f"No existe la Orden {orden_id}"
            )
        return cargadas[0]

    def listar(self) -> list[OrdenReparacion]:
        return self._leer(FILTRO_TODAS, {}, lambda o: True)

    def obtener_para_modificar(self, orden_id: str) -> OrdenReparacion:
        self._exigir_transaccion("Leer una Orden para modificarla")
        ejecutor = self._unidad.ejecutor()
        # Un solo envio: lo que sigue al bloqueo corre despues de obtenerlo,
        # cada consulta con su propio instante, y la Orden ya no cambia.
        cargadas = cargar_en_un_envio(
            ejecutor, [orden_id], antes=(_BLOQUEAR, {"codigo": orden_id})
        )
        if not cargadas:
            raise EntidadPersistidaNoEncontradaError(
                f"No existe la Orden {orden_id}"
            )
        instantanea = cargadas[0]
        instantaneas = self._instantaneas()
        # Pedirla otra vez en el comando conserva la marca: lo que ya se
        # cargo sigue siendo la Orden de esta transaccion.
        anterior = instantaneas.get(orden_id)
        instantanea.marca = anterior.marca if anterior else uuid4().hex
        instantaneas[orden_id] = instantanea
        entregada = instantanea.orden.model_copy(deep=True)
        _marcar(entregada, instantanea.marca)
        return entregada

    def reservar_codigo(self) -> str:
        self._exigir_transaccion("Reservar un numero de Orden")
        ejecutor = self._unidad.ejecutor()
        # La secuencia nunca repite, pero una Orden pudo guardarse con un
        # numero explicito (importada o de prueba): ese no se devuelve.
        while True:
            siguiente = ejecutor.fila(_SIGUIENTE_NUMERO)
            if not siguiente.usado:
                return siguiente.codigo

    def guardar(self, orden: OrdenReparacion) -> None:
        with self._unidad.transaccion():
            ejecutor = self._unidad.ejecutor()
            instantaneas = self._instantaneas()
            previa = instantaneas.get(orden.id)
            if previa is None:
                _exigir_orden_nueva(ejecutor, orden)
            else:
                _exigir_procedencia(orden, previa)
            _exigir_partes_soportadas(orden)
            if previa is not None:
                if orden == previa.orden:
                    return  # idempotente: nada cambio
                if previa.orden.esta_cerrada and not extiende_con_edicion(
                    previa.orden, orden
                ):
                    raise ConflictoDeEscrituraError(
                        f"La Orden {orden.id} ya esta cerrada: no se modifica."
                    )
            guardado = _Guardado(self._unidad, ejecutor, orden, previa)
            instantaneas[orden.id] = guardado.escribir()

    # --- Consultas dedicadas de E2 (slice A5) -------------------------------

    def listar_abiertas(self) -> list[OrdenReparacion]:
        return self._leer(FILTRO_ABIERTAS, {}, lambda o: not o.esta_cerrada)

    def listar_por_dni_cliente(self, dni: str) -> list[OrdenReparacion]:
        # Con None coincidirian los clientes sin DNI en JSON (en SQL,
        # ninguno): se rechaza en las dos.
        if dni is None:
            raise ValueError("El DNI a buscar no puede ser None.")
        return self._leer(
            FILTRO_DNI,
            {"dni": dni},
            lambda o: o.cliente is not None and o.cliente.dni == dni,
        )

    def clientes_por_dni(self, dni: str) -> list[Cliente]:
        if dni is None:
            raise ValueError("El DNI a buscar no puede ser None.")
        with self._unidad.lectura() as lector:
            filas = lector.filas(_CLIENTES_POR_DNI, {"dni": dni})
        return [
            Cliente(
                id=f.codigo,
                dni=f.numero_normalizado,
                nombre_apellido=f.nombre,
                telefono=f.telefono,
                email=f.email,
            )
            for f in filas
        ]

    def buscar_clientes(
        self, criterio: CriterioInterpretado, limite: int
    ) -> list[ClienteEncontrado]:
        with self._unidad.lectura() as lector:
            return buscar_clientes(lector, criterio, limite)

    def cliente_registrado(self, cliente_id: str) -> Cliente | None:
        with self._unidad.lectura() as lector:
            filas = lector.filas(_CLIENTE_REGISTRADO, {"codigo": cliente_id})
        return (
            Cliente(
                id=filas[0].codigo,
                dni=filas[0].numero_normalizado,
                nombre_apellido=filas[0].nombre,
                telefono=filas[0].telefono,
                email=filas[0].email,
            )
            if filas
            else None
        )

    def actualizar_cliente(
        self,
        cliente: Cliente,
        *,
        orden_id: str,
        paso: HistorialWorkflow | None,
    ) -> None:
        self._exigir_transaccion("Modificar los datos de un cliente")
        ejecutor = self._unidad.ejecutor()
        fila = ejecutor.fila(_CLIENTE, {"codigo": cliente.id})
        if fila is None:
            raise EntidadPersistidaNoEncontradaError(
                f"No existe el cliente {cliente.id}"
            )
        ejecutor.ejecutar(
            _ACTUALIZAR_CLIENTE,
            {
                "id": fila.id,
                "nombre": cliente.nombre_apellido,
                "telefono": cliente.telefono,
                "email": cliente.email,
            },
        )
        if paso is None:
            return
        # Orden cerrada: solo se agrega el evento (el trigger lo admite).
        referencia = paso.tipo_referencia.value
        equivalencias = {
            (f.tipo_referencia, f.accion): f.tipo_evento_id
            for f in ejecutor.filas(
                _EQUIVALENCIAS, {"referencias": [paso.referencia_id]}
            )
        }
        tipo_evento = equivalencias.get(
            (referencia, paso.accion)
        ) or equivalencias.get((referencia, None))
        if tipo_evento is None:
            raise PersistenciaError(
                f"El paso {paso.referencia_id} ({paso.accion}) no tiene "
                "equivalencia en rma.equivalencia_historial."
            )
        ids = ejecutor.fila(
            _IDS_DE_EVENTO, {"orden": orden_id, "usuario": paso.usuario_id}
        )
        ejecutor.ejecutar_lote(
            _INSERTAR_EVENTO,
            [
                {
                    "orden": ids.orden,
                    "tipo_evento": tipo_evento,
                    "accion": accion_del_comando(
                        self._unidad,
                        ejecutor,
                        operacion=paso.referencia_id,
                        usuario=ids.usuario,
                        orden=ids.orden,
                    ),
                    "fecha": paso.fecha,
                    "responsable": "USUARIO",
                    "usuario": ids.usuario,
                    "rol": paso.rol.value if paso.rol else None,
                    "detalle": None,
                    "ejecucion": None,
                    "pago": None,
                    "observacion": paso.observacion,
                    "tipo_referencia": referencia,
                    "referencia_id": paso.referencia_id,
                    "accion_historial": paso.accion,
                }
            ],
        )

    def listar_por_equipo(self, equipo_id: str) -> list[OrdenReparacion]:
        return self._leer(
            FILTRO_EQUIPO_ID,
            {"equipo": equipo_id},
            lambda o: o.equipo.id == equipo_id,
        )

    def listar_por_producto_rt(
        self, producto_id: str
    ) -> list[OrdenReparacion]:
        return self._leer(
            FILTRO_PRODUCTO_RT,
            {"producto": producto_id},
            lambda o: o.producto_rt_id == producto_id,
        )

    def listar_por_identificador_provisional(
        self, valor: str
    ) -> list[OrdenReparacion]:
        valor = valor.strip()
        return self._leer(
            FILTRO_IDENTIFICADOR_PROVISIONAL,
            {"valor": valor},
            lambda o: o.equipo.identificador_provisional == valor,
        )

    def listar_por_identificacion_equipo(
        self, *, imei: str | None, numero_serie: str | None
    ) -> list[OrdenReparacion]:
        if not imei and not numero_serie:
            raise ValueError("Hace falta el IMEI o el numero de serie.")

        def limpio(valor: str | None) -> str | None:
            texto = "".join((valor or "").split()).upper()
            return texto or None

        return self._leer(
            FILTRO_EQUIPO,
            {"imei": limpio(imei), "serie": limpio(numero_serie)},
            lambda o: coincide_identificacion(o, imei, numero_serie),
        )

    def listar_con_reservas(
        self, insumo_ids: Collection[str] | None = None
    ) -> list[OrdenReparacion]:
        if isinstance(insumo_ids, str):
            # Un str tambien es Collection[str]: se tomaria letra por letra.
            raise ValueError(
                "insumo_ids es una coleccion de IDs, no un str: "
                f"usar [{insumo_ids!r}]."
            )
        buscados = None if insumo_ids is None else sorted(set(insumo_ids))
        if buscados == []:
            return []

        def con_reserva(orden: OrdenReparacion) -> bool:
            return any(
                m.tipo is TipoMovimientoInsumo.RESERVA
                and (buscados is None or m.insumo_id in buscados)
                for m in orden.movimientos_insumo
            )

        return self._leer(FILTRO_RESERVAS, {"claves": buscados}, con_reserva)

    def listar_con_movimientos(
        self,
        insumo_id: str | None = None,
        *,
        desde: datetime | None = None,
        hasta: datetime | None = None,
    ) -> list[OrdenReparacion]:
        return self._leer(
            FILTRO_MOVIMIENTOS,
            {"clave": insumo_id, "desde": desde, "hasta": hasta},
            lambda o: any(
                movimiento_en(m, insumo_id, desde, hasta)
                for m in o.movimientos_insumo
            ),
        )

    def precargar(
        self,
        *,
        todas: bool = False,
        abiertas: bool = False,
        con_reservas: bool = False,
        insumo_id: str | None = None,
    ) -> None:
        # Sin un instante fijo cada lectura decide por su cuenta (QA-A2-M2).
        if not self._unidad.en_curso() or (
            not self._unidad.lectura_de_un_instante()
        ):
            return
        pedidos: list[tuple[Consulta, dict[str, Any]]] = []
        if todas:
            pedidos.append((FILTRO_TODAS, {}))
        if abiertas:
            pedidos.append((FILTRO_ABIERTAS, {}))
        if con_reservas:
            pedidos.append((FILTRO_RESERVAS, {"claves": None}))
        if insumo_id is not None:
            pedidos.append((FILTRO_RESERVAS, {"claves": [insumo_id]}))
            pedidos.append(
                (
                    FILTRO_MOVIMIENTOS,
                    {"clave": insumo_id, "desde": None, "hasta": None},
                )
            )
        self._unidad.anticipar(pedidos)
        with self._unidad.lectura() as lector:
            lotes = lector.filas_en_lote(pedidos)
            codigos = sorted({f.codigo for filas in lotes for f in filas})
            cargadas = cargar_en_un_envio(lector, codigos)
        self._unidad.datos_de_transaccion()[_PRECARGADAS] = {
            instantanea.orden.id: instantanea.orden for instantanea in cargadas
        }

    def claves_de_fotos(self) -> frozenset[str]:
        # Una sola consulta: un solo instante. Las fotos solo crecen.
        with self._unidad.lectura() as lector:
            return claves_de_fotos(lector)

    # --- Lectura consistente (A5, QA-A2-M2) ---------------------------------

    def _leer(
        self,
        consulta_: Consulta,
        parametros: dict[str, Any],
        incluye: Callable[[OrdenReparacion], bool],
        codigos: list[str] | None = None,
    ) -> list[OrdenReparacion]:
        """Las Ordenes que cumplen ``incluye``, por numero ascendente.

        ``consulta_`` (un filtro registrado) trae las candidatas de la
        base con su version; el resultado lo decide ``incluye``, como en
        JSON. ``codigos``: las candidatas, si ya se saben; con un instante
        fijo el filtro no hace falta.
        """
        with self._unidad.lectura() as lector:
            if self._unidad.lectura_de_un_instante():
                if codigos is None:
                    codigos = [
                        f.codigo for f in lector.filas(consulta_, parametros)
                    ]
                ordenes = self._del_instante(lector, codigos)
                return [o for o in ordenes if incluye(o)]
            cargadas = self._cargar_sin_mezclar(lector, consulta_, parametros)
        return self._en_la_vista_del_comando(cargadas, incluye)

    def _del_instante(
        self, lector, codigos: list[str]
    ) -> list[OrdenReparacion]:
        """Las Ordenes de un instante fijo, por numero ascendente: las que
        ``precargar`` ya trajo (una copia: se entregan a varios) y el resto
        de la base. Un instante fijo no cambia: no hay nada que revalidar."""
        previas: dict[str, OrdenReparacion] = (
            self._unidad.datos_de_transaccion().get(_PRECARGADAS, {})
        )
        faltan = [c for c in codigos if c not in previas]
        leidas = {
            i.orden.id: i.orden for i in cargar_en_un_envio(lector, faltan)
        }
        return [
            leidas[codigo]
            if codigo in leidas
            else previas[codigo].model_copy(deep=True)
            for codigo in sorted(set(codigos))
            if codigo in leidas or codigo in previas
        ]

    def _cargar_sin_mezclar(
        self, lector, consulta_: Consulta, parametros: dict[str, Any]
    ) -> list[Instantanea]:
        """Una carga que no mezcla dos instantes de una Orden: la version
        de cada candidata es la misma al filtrar, al cargar y al terminar."""
        for _ in range(_INTENTOS_DE_LECTURA):
            versiones = {
                f.codigo: f.version
                for f in lector.filas(consulta_, parametros)
            }
            if not versiones:
                return []
            cargadas = cargar_ordenes(lector, sorted(versiones))
            finales = versiones_de(lector, sorted(versiones))
            if finales == versiones and all(
                i.version == versiones[i.orden.id] for i in cargadas
            ):
                return cargadas
        error = ConflictoDeEscrituraError(
            "Las Ordenes cambiaron mientras se leian: reintenta."
        )
        error.reintentable = True
        raise error

    def _en_la_vista_del_comando(
        self,
        cargadas: list[Instantanea],
        incluye: Callable[[OrdenReparacion], bool],
    ) -> list[OrdenReparacion]:
        """Cada Orden en una sola version por comando (QA-E2-1).

        Las que el comando bloqueo o escribio, como estan. Las demas, la
        primera version que leyo: tambien las que ya no pasan el filtro
        SQL, porque se evaluan sobre esa version.
        """
        propias = self._instantaneas()
        leidas: dict[str, OrdenReparacion] = (
            self._unidad.datos_de_transaccion().setdefault(_LEIDAS, {})
        )
        vista: dict[str, OrdenReparacion] = {}
        for instantanea in cargadas:
            orden = instantanea.orden
            if orden.id not in propias:
                orden = leidas.setdefault(orden.id, orden)
            vista[orden.id] = orden
        for codigo, orden in leidas.items():
            if codigo not in propias:
                vista.setdefault(codigo, orden)
        return [
            vista[codigo].model_copy(deep=True)
            for codigo in sorted(vista)
            if incluye(vista[codigo])
        ]

    # --- Interno -----------------------------------------------------------

    def _exigir_transaccion(self, operacion: str) -> None:
        if not self._unidad.en_curso():
            raise PersistenciaError(
                f"{operacion} exige una transaccion en curso: el caso de "
                "uso debe abrirla con contexto.transaccion()."
            )

    def _instantaneas(self) -> dict[str, Instantanea]:
        return self._unidad.datos_de_transaccion().setdefault(
            _INSTANTANEAS, {}
        )


def _marcar(orden: OrdenReparacion, marca: str) -> None:
    """Fuera de los campos: no cambia la igualdad ni lo que se serializa,
    y ``model_copy`` la conserva."""
    orden.__dict__[_MARCA] = marca


def _marca_de(orden: OrdenReparacion) -> str | None:
    return orden.__dict__.get(_MARCA)


def _sin_instantanea(orden: OrdenReparacion) -> PersistenciaError:
    return PersistenciaError(
        f"La Orden {orden.id} no es nueva y no viene de "
        "obtener_para_modificar en esta transaccion: no se guarda. El caso "
        "de uso debe modificarla con orden_para_modificar()."
    )


def _exigir_orden_nueva(ejecutor: EjecutorSql, orden: OrdenReparacion) -> None:
    """Sin instantanea solo se inserta. Una Orden con marca salio de otra:
    con otro codigo no pasa a ser un alta. Un alta simultanea del mismo
    codigo, que aca no se ve, la frena la unicidad al insertar."""
    if (
        _marca_de(orden) is not None
        or ejecutor.fila(_EXISTE, {"codigo": orden.id}) is not None
    ):
        raise _sin_instantanea(orden)


def _exigir_procedencia(orden: OrdenReparacion, previa: Instantanea) -> None:
    """Lo que llega salio de la instantanea de esa Orden. Una instantanea
    sin marca es de un alta de esta transaccion: esa fila no la pudo
    escribir nadie mas."""
    if previa.marca is not None and _marca_de(orden) != previa.marca:
        raise _sin_instantanea(orden)


def _exigir_partes_soportadas(orden: OrdenReparacion) -> None:
    """Lo que todavia no se guarda se rechaza; nunca se pierde."""
    sin_operacion = sorted(
        {
            m.tipo.value
            for m in orden.movimientos_insumo
            if m.tipo not in _TIPOS_DE_MOVIMIENTO
        }
    )
    if sin_operacion:
        raise PersistenciaError(
            f"La Orden {orden.id} tiene movimientos sin operacion habilitada "
            f"en el libro (DI-5): {', '.join(sin_operacion)}."
        )
    for nombre in ("comprobante_recepcion", "comprobante_final"):
        documento = getattr(orden.documentos, nombre)
        if documento.generado != (documento.fecha_generacion is not None):
            raise PersistenciaError(
                f"La marca {nombre} de la Orden {orden.id} no tiene fecha."
            )
    garantia = orden.documentos.garantia_reparacion
    if garantia.generado != (garantia.fecha_generacion is not None):
        raise PersistenciaError(
            f"La marca garantia_reparacion de la Orden {orden.id} no tiene "
            "fecha."
        )
    _exigir_representable(orden)


def _exigir_representable(orden: OrdenReparacion) -> None:
    """Lo que el esquema no puede reconstruir igual se rechaza: se perderia
    en silencio al releer."""
    recepcion = orden.recepcion
    if (
        recepcion
        and recepcion.registros_checkin
        and recepcion.datos.checkin
        is not recepcion.registros_checkin[-1].realizado
    ):
        raise PersistenciaError(
            f"La Orden {orden.id}: el check-in vigente no es el del ultimo "
            "registro."
        )
    entregada = orden.estado_workflow is EstadoWorkflow.ENTREGADA
    if (orden.entrega is not None and not entregada) or (
        orden.devolucion is not None and entregada
    ):
        raise PersistenciaError(
            f"La Orden {orden.id}: la salida del equipo no corresponde al "
            f"estado {orden.estado_workflow.value}."
        )
    for documento in orden.documentos.emitidos:
        if documento.orden_id != orden.id:
            raise PersistenciaError(
                f"El documento {documento.id} es de la Orden "
                f"{documento.orden_id}, no de {orden.id}."
            )


# --- Guardado ---------------------------------------------------------------


class _Guardado:
    """Un ``guardar``: compara ``orden`` con ``previa`` y escribe."""

    def __init__(
        self,
        unidad: UnidadDeTrabajoPostgres,
        ejecutor: EjecutorSql,
        orden: OrdenReparacion,
        previa: Instantanea | None,
    ) -> None:
        self._unidad = unidad
        self._ej = ejecutor
        self._orden = orden
        self._previa = previa
        self._ids: dict[str, dict[str, UUID]] = {}
        self._detalles = dict(previa.detalles) if previa else {}
        self._versiones = (
            {k: list(v) for k, v in previa.versiones.items()} if previa else {}
        )
        self._tomas = dict(previa.tomas) if previa else {}
        self._ejecuciones = dict(previa.ejecuciones) if previa else {}
        self._documentos = dict(previa.documentos) if previa else {}
        self._pagos = dict(previa.pagos) if previa else {}
        # DEC-AJ-10: uuid de los registros de ajuste ya resueltos.
        self._uuids_descuento: dict[str, UUID] = {}
        self._movimientos = dict(previa.movimientos) if previa else {}
        self._checkin_ingreso = previa.checkin_ingreso if previa else None
        # De ``_resolver_referencias``.
        self._tipo_dni: Any = None
        self._equivalencias: dict[tuple[str, str, str | None], UUID] = {}

    # --- Flujo ---------------------------------------------------------------

    def escribir(self) -> Instantanea:
        orden, previa = self._orden, self._previa
        self._resolver_referencias()
        if previa is not None:
            # REQ023: la edicion se registra antes de cualquier otra
            # escritura; los guardas de Orden cerrada la consultan.
            self._edicion_administrativa(previa.id)
            # REQ025: la reclasificacion, antes del cambio de origen.
            self._reclasificaciones(previa.id)
        cliente_id = self._cliente()
        equipo_id = self._equipo()
        raiz = self._raiz(cliente_id, equipo_id)
        if previa is None:
            fila = self._ej.fila(
                _INSERTAR_ORDEN,
                {
                    **raiz,
                    "codigo": orden.id,
                    "origen": orden.origen.value,
                    "orden_origen_id": self._id_orden_origen(),
                    "creada_en": orden.created_at,
                },
            )
            orden_id, version = fila.id, fila.version
            self._detalles_origen(orden_id)
        else:
            orden_id, version = previa.id, previa.version
            if orden.orden_origen_id != previa.orden.orden_origen_id:
                self._inmutable("el origen de la Orden")
            # REQ025: el origen cambia solo con una reclasificacion nueva.
            if orden.origen != previa.orden.origen and not (
                self._reclasificacion_nueva() is not None
            ):
                self._inmutable("el origen de la Orden")
            if orden.detalles_origen_ids != previa.orden.detalles_origen_ids:
                self._inmutable("los Detalles de origen")
            if (
                orden.vigencia_garantia_origen
                != previa.orden.vigencia_garantia_origen
            ):
                self._inmutable("la validacion de la garantia")
            if orden.created_at != previa.orden.created_at:
                self._inmutable("la fecha de alta")
            if orden.modelo_garantia != previa.orden.modelo_garantia:
                self._inmutable("el modelo de garantia")
        self._recepcion(orden_id)
        self._ajustes_garantia_orden(orden_id)
        self._todos_los_detalles(orden_id)
        self._todas_las_tomas(orden_id)
        self._todas_las_ejecuciones(orden_id)
        self._todos_los_controles()
        self._todas_las_evaluaciones()
        self._movimientos_de(orden_id)
        verificar_stock_esperado(self._unidad, self._ej)
        self._fotos(orden_id)
        self._documentos_emitidos(orden_id)
        self._salida(orden_id)
        self._correcciones_entrega(orden_id)
        self._pagos_de(orden_id)
        self._devoluciones(orden_id)
        self._descuentos(orden_id)
        self._recalculos_ajuste(orden_id)
        self._seguimientos_retiro(orden_id)
        self._comunicaciones(orden_id)
        self._correcciones_equipo(orden_id)
        self._checklists(orden_id)
        self._historial(orden_id)
        # La raiz va al final: si este guardar cierra la Orden, nada se
        # inserta despues del cierre (diseno fisico, regla 9).
        cerrada_en = orden.updated_at if orden.esta_cerrada else None
        if previa is None:
            if cerrada_en is not None:
                version = self._actualizar_raiz(
                    orden_id, version, raiz, cerrada_en
                )
        else:
            version = self._actualizar_raiz(
                orden_id, version, raiz, cerrada_en
            )
        return Instantanea(
            orden=orden.model_copy(deep=True),
            id=orden_id,
            version=version,
            cliente=cliente_id,
            equipo=equipo_id,
            detalles=self._detalles,
            versiones=self._versiones,
            tomas=self._tomas,
            ejecuciones=self._ejecuciones,
            tiene_recepcion=orden.recepcion is not None,
            checkin_ingreso=self._checkin_ingreso,
            documentos=self._documentos,
            pagos=self._pagos,
            movimientos=self._movimientos,
            marca=previa.marca if previa else None,
        )

    def _actualizar_raiz(
        self,
        orden_id: UUID,
        version: int,
        raiz: dict[str, Any],
        cerrada_en: datetime | None,
    ) -> int:
        fila = self._ej.fila(
            _ACTUALIZAR_ORDEN,
            {
                **raiz,
                "id": orden_id,
                "version": version,
                "cerrada_en": cerrada_en,
            },
        )
        if fila is None:
            raise ConflictoDeEscrituraError(
                f"La Orden {self._orden.id} cambio mientras se modificaba "
                f"(se leyo la version {version})."
            )
        return fila.version

    # --- Errores -------------------------------------------------------------

    def _inmutable(self, que: str) -> None:
        """Cambio algo que ya estaba guardado y no cambia (DA-1)."""
        raise PersistenciaError(
            f"La Orden {self._orden.id}: cambio {que}, que ya estaba "
            "guardado y es inmutable."
        )

    def _exigir_prefijo(self, que: str, previas: list, nuevas: list) -> list:
        """Las entradas nuevas de una lista que solo crece."""
        if nuevas[: len(previas)] != previas:
            self._inmutable(que)
        return nuevas[len(previas) :]

    def _con_posicion(
        self, que: str, previas: list, nuevas: list
    ) -> Iterator[tuple[int, Any]]:
        """Las entradas nuevas de una lista, con su lugar en ella."""
        agregadas = self._exigir_prefijo(que, previas, nuevas)
        return enumerate(agregadas, len(previas) + 1)

    # --- Referencias ---------------------------------------------------------

    def _resolver_referencias(self) -> None:
        orden = self._orden
        usuarios: set[str] = set()
        tipos: set[str] = set()
        insumos: set[str] = set()
        recepcion = orden.recepcion
        if recepcion:
            usuarios.add(recepcion.registrado_por)
            if recepcion.confirmacion:
                usuarios.add(recepcion.confirmacion.usuario_id)
            if recepcion.no_recibido:
                usuarios.add(recepcion.no_recibido.usuario_id)
            for version in recepcion.versiones_anteriores:
                usuarios.update(
                    (version.registrado_por, version.reemplazado_por)
                )
            usuarios.update(n.usuario_id for n in recepcion.notas)
            usuarios.update(c.usuario_id for c in recepcion.registros_checkin)
        if orden.garantia:
            usuarios.update(a.usuario_id for a in orden.garantia.ajustes)
        usuarios.update(f.usuario_id for f in orden.fotos)
        usuarios.update(
            d.usuario_id for d in orden.documentos.emitidos if d.usuario_id
        )
        salida = orden.entrega or orden.devolucion
        if salida:
            usuarios.add(salida.entregado_por)
        modelos: set[str] = {orden.equipo.modelo_tecnico_id} - {None}
        for detalle in orden.reparaciones_detail:
            tipos.add(detalle.tipo_reparacion_id)
            # DEC-AJ-12: la copia del modelo y de quien definio el precio.
            for definicion in (detalle, *detalle.definiciones_anteriores):
                if definicion.modelo_equipo_id:
                    modelos.add(definicion.modelo_equipo_id)
                if definicion.precio_definido_por:
                    usuarios.add(definicion.precio_definido_por)
            for anterior in detalle.definiciones_anteriores:
                tipos.add(anterior.tipo_reparacion_id)
                usuarios.add(anterior.usuario_id)
            if detalle.control_usuario_id:
                usuarios.add(detalle.control_usuario_id)
            if detalle.cancelacion:
                usuarios.add(detalle.cancelacion.usuario_id)
            if detalle.solicitud_desistimiento:
                usuarios.add(detalle.solicitud_desistimiento.usuario_id)
            usuarios.update(a.usuario_id for a in detalle.autorizaciones)
            usuarios.update(a.usuario_id for a in detalle.ajustes_garantia)
            # DEC-AJ-14: las piezas elegidas.
            for eleccion in detalle.piezas:
                usuarios.add(eleccion.usuario_id)
                tipos.add(eleccion.tipo_reparacion_id)
                if eleccion.insumo_id:
                    insumos.add(eleccion.insumo_id)
                if eleccion.modelo_equipo_id:
                    modelos.add(eleccion.modelo_equipo_id)
            usuarios.update(c.usuario_id for c in detalle.controles)
            usuarios.update(e.usuario_id for e in detalle.evaluaciones)
        for toma in orden.tomas:
            usuarios.add(toma.usuario_id)
            if toma.liberada_por:
                usuarios.add(toma.liberada_por)
        for ejecucion in orden.ejecuciones:
            usuarios.add(ejecucion.usuario_id)
            insumos.update(i.insumo_id for i in ejecucion.insumos_utilizados)
        for movimiento in orden.movimientos_insumo:
            insumos.add(movimiento.insumo_id)
            if movimiento.usuario_id:
                usuarios.add(movimiento.usuario_id)
        usuarios.update(p.usuario_id for p in orden.historial if p.usuario_id)
        resumen = orden.resumen_pago
        medios = {p.metodo for p in resumen.pagos}
        medios.update(d.medio for d in resumen.devoluciones)
        for pago in resumen.pagos:
            usuarios.add(pago.usuario_id)
            if pago.anulacion:
                usuarios.add(pago.anulacion.usuario_id)
        usuarios.update(d.usuario_id for d in resumen.devoluciones)
        usuarios.update(d.usuario_id for d in orden.descuentos)
        usuarios.update(
            d.reversion.usuario_id for d in orden.descuentos if d.reversion
        )
        usuarios.update(r.usuario_id for r in orden.recalculos_ajuste)
        usuarios.update(s.usuario_id for s in orden.seguimientos_retiro)
        usuarios.update(c.usuario_id for c in orden.correcciones_equipo)
        usuarios.update(e.usuario_id for e in orden.ediciones_administrativas)
        usuarios.update(c.usuario_id for c in orden.correcciones_entrega)
        usuarios.update(r.usuario_id for r in orden.reclasificaciones)
        usuarios.update(c.usuario_id for c in orden.checklists_recepcion)
        usuarios.update(
            c.usuario_id for c in orden.confirmaciones_informacion_faltante
        )
        for comunicacion in orden.comunicaciones:
            usuarios.add(comunicacion.usuario_id)
            if comunicacion.confirmacion:
                usuarios.add(comunicacion.confirmacion.usuario_id)
        usuarios.update(
            v.excepcion.usuario_id
            for v in orden.vigencia_garantia_origen
            if v.excepcion
        )
        pedidos = {
            "usuario": usuarios,
            "tipo_reparacion": tipos,
            "mesa_trabajo": {toma.estacion_id for toma in orden.tomas},
            "insumo": insumos,
            "modelo_equipo": modelos,
            "orden": {orden.orden_origen_id} - {None},
            "medio_pago": medios,
        }
        # Todas las referencias en un solo envio, con lo demas de catalogo
        # que este guardar va a necesitar.
        tablas = {t: codigos for t, codigos in pedidos.items() if codigos}
        previos = len(self._previa.orden.historial) if self._previa else 0
        referencias = {p.referencia_id for p in orden.historial[previos:]}
        lotes = self._ej.filas_en_lote(
            [
                (_TIPO_DNI, ()),
                (_EQUIVALENCIAS, {"referencias": sorted(referencias)}),
                *(
                    (_IDS[tabla], {"codigos": sorted(codigos)})
                    for tabla, codigos in tablas.items()
                ),
            ]
        )
        self._tipo_dni = lotes[0][0]
        self._equivalencias = {
            (f.tipo_referencia, f.referencia_id, f.accion): f.tipo_evento_id
            for f in lotes[1]
        }
        filas_de = dict(zip(tablas, lotes[2:], strict=True))
        for tabla, codigos in pedidos.items():
            encontrados = {
                fila.codigo: fila.id for fila in filas_de.get(tabla, [])
            }
            faltan = sorted(set(codigos) - set(encontrados))
            if faltan:
                raise PersistenciaError(
                    f"La Orden {orden.id} referencia en {tabla} codigos que "
                    f"no existen en la base: {', '.join(faltan)}."
                )
            self._ids[tabla] = encontrados

    def _id(self, tabla: str, codigo: str | None) -> UUID | None:
        return None if codigo is None else self._ids[tabla][codigo]

    def _id_orden_origen(self) -> UUID | None:
        return self._id("orden", self._orden.orden_origen_id)

    # --- Cliente y equipo ----------------------------------------------------

    def _cliente(self) -> UUID | None:
        cliente = self._orden.cliente
        previa = self._previa
        if cliente is None:
            return None
        if previa is not None and previa.orden.cliente == cliente:
            return previa.cliente
        # Cliente compartido (DA-8): se mantiene con los datos de la copia
        # mas reciente; la Orden conserva su propia copia.
        fila = self._ej.fila(_CLIENTE, {"codigo": cliente.id})
        datos = {
            "nombre": cliente.nombre_apellido,
            "telefono": cliente.telefono,
            "email": cliente.email,
        }
        if fila is None:
            # A3-3: otra alta simultanea pudo crear el mismo cliente nuevo.
            # El INSERT espera a que confirme y no hace nada; se relee
            # bloqueado y sigue como un cliente existente.
            nuevo = self._ej.fila(
                _INSERTAR_CLIENTE, {"codigo": cliente.id, **datos}
            )
            if nuevo is None:
                fila = self._ej.fila(_CLIENTE, {"codigo": cliente.id})
        if fila is None:
            cliente_id = nuevo.id
        else:
            cliente_id = fila.id
            # REQ005: una Orden nueva que reutiliza el cliente sin informar
            # su email no lo borra.
            if previa is None and datos["email"] is None:
                datos["email"] = fila.email
            if (fila.nombre, fila.telefono, fila.email) != tuple(
                datos.values()
            ):
                self._ej.ejecutar(
                    _ACTUALIZAR_CLIENTE, {"id": cliente_id, **datos}
                )
        # REQ005: el documento solo cambia si la Orden trae uno distinto del
        # que tenia; sin DNI (o con la copia de antes) no se cierra el vigente.
        anterior = previa.orden.cliente if previa is not None else None
        if cliente.dni and (
            anterior is None
            or anterior.id != cliente.id
            or anterior.dni != cliente.dni
        ):
            self._documento(cliente_id, cliente.dni)
        return cliente_id

    def _documento(self, cliente_id: UUID, dni: str | None) -> None:
        tipo = self._tipo_dni
        vigente = self._ej.fila(
            _DOCUMENTO_VIGENTE, {"cliente": cliente_id, "tipo": tipo.id}
        )
        if vigente is not None and vigente.numero_normalizado == dni:
            return
        if vigente is not None:
            self._ej.ejecutar(_CERRAR_DOCUMENTO, {"id": vigente.id})
        if dni:
            self._ej.ejecutar(
                _INSERTAR_DOCUMENTO,
                {
                    "cliente": cliente_id,
                    "tipo": tipo.id,
                    "exige": tipo.exige_unicidad,
                    "numero": dni,
                },
            )

    def _equipo(self) -> UUID:
        equipo = self._orden.equipo
        previa = self._previa
        if previa is not None and previa.orden.equipo == equipo:
            return previa.equipo
        datos = {
            "imei": equipo.imei,
            "numero_serie": equipo.numero_serie,
            "modelo": self._id("modelo_equipo", equipo.modelo_tecnico_id),
            "capacidad": equipo.capacidad,
            "color": equipo.color,
            "identificador_provisional": equipo.identificador_provisional,
        }
        fila = self._ej.fila(_EQUIPO, {"codigo": equipo.id})
        if fila is None:
            # A3-3, como el cliente: el de otra alta simultanea se relee.
            nuevo = self._ej.fila(
                _INSERTAR_EQUIPO, {"codigo": equipo.id, **datos}
            )
            if nuevo is not None:
                return nuevo.id
            fila = self._ej.fila(_EQUIPO, {"codigo": equipo.id})
        actuales = (
            fila.imei,
            fila.numero_serie,
            fila.modelo_equipo_id,
            fila.capacidad_texto,
            fila.color,
            # Sin provisional en esta Orden no se pide borrar el del equipo.
            fila.identificador_provisional
            if equipo.identificador_provisional is not None
            else None,
        )
        if actuales != tuple(datos.values()):
            self._ej.ejecutar(_ACTUALIZAR_EQUIPO, {"id": fila.id, **datos})
        return fila.id

    # --- Raiz ----------------------------------------------------------------

    def _raiz(
        self, cliente_id: UUID | None, equipo_id: UUID
    ) -> dict[str, Any]:
        orden = self._orden
        cliente, equipo, documentos = (
            orden.cliente,
            orden.equipo,
            orden.documentos,
        )
        garantia = orden.garantia
        return {
            "estado_workflow": orden.estado_workflow.value,
            "posicion_proceso": orden.current_process,
            "prioridad": orden.prioridad,
            "referencia_rt": orden.referencia_rt,
            # VAL-09: solo en el alta (el trigger lo deja fijo).
            "producto_rt_id": orden.producto_rt_id,
            "cliente_id": cliente_id,
            "equipo_id": equipo_id,
            "cliente_tipo_persona": "FISICA" if cliente else None,
            "cliente_nombre": cliente.nombre_apellido if cliente else None,
            "cliente_documento_tipo": (
                "DNI" if cliente and cliente.dni else None
            ),
            "cliente_documento_numero": cliente.dni if cliente else None,
            "cliente_telefono": cliente.telefono if cliente else None,
            "cliente_email": cliente.email if cliente else None,
            "equipo_modelo_equipo_id": self._id(
                "modelo_equipo", equipo.modelo_tecnico_id
            ),
            "equipo_marca": equipo.marca,
            "equipo_modelo": equipo.modelo,
            "equipo_variante": equipo.variante,
            "equipo_capacidad_texto": equipo.capacidad,
            "equipo_color": equipo.color,
            "equipo_imei": equipo.imei,
            "equipo_numero_serie": equipo.numero_serie,
            "equipo_tipo_producto_id": equipo.tipo_producto_id,
            "falla_reportada": equipo.falla_reportada,
            "comprobante_recepcion_generado_en": (
                documentos.comprobante_recepcion.fecha_generacion
            ),
            "comprobante_final_generado_en": (
                documentos.comprobante_final.fecha_generacion
            ),
            "garantia_generada_en": (
                documentos.garantia_reparacion.fecha_generacion
            ),
            "actualizado_en": orden.updated_at,
            # REQ025: el origen solo cambia con una reclasificacion.
            "origen": orden.origen.value,
            # REQ024: informativo.
            "es_garantia": orden.es_garantia,
            # DEC-AJ-93: el modelo solo en el alta (un trigger lo fija).
            "modelo_garantia": orden.modelo_garantia.value,
            "garantia_dias_ok": garantia.dias_ok if garantia else None,
            "garantia_dias_no_ok": garantia.dias_no_ok if garantia else None,
            "garantia_dias_sugeridos": (
                garantia.dias_sugeridos if garantia else None
            ),
            "garantia_dias": garantia.dias if garantia else None,
            "garantia_vence_referencia": (
                garantia.vence_referencia if garantia else None
            ),
        }

    def _detalles_origen(self, orden_id: UUID) -> None:
        orden = self._orden
        if not orden.detalles_origen_ids:
            return
        origen = self._id_orden_origen()
        if origen is None:
            raise PersistenciaError(
                f"La Orden {orden.id} tiene Detalles de origen sin Orden de "
                "origen."
            )
        vigencias = {v.detalle_id: v for v in orden.vigencia_garantia_origen}
        if set(vigencias) - set(orden.detalles_origen_ids):
            raise PersistenciaError(
                f"La Orden {orden.id} evalua la garantia de Detalles que no "
                "reclama."
            )
        for posicion, codigo in enumerate(orden.detalles_origen_ids, 1):
            vigencia = vigencias.get(codigo)
            self._ej.ejecutar(
                _INSERTAR_DETALLE_ORIGEN,
                {
                    "orden": orden_id,
                    "origen": origen,
                    "detalle": self._detalle_de_origen(codigo),
                    "posicion": posicion,
                    "garantia_dias": (
                        vigencia.garantia_dias if vigencia else None
                    ),
                    "garantia_vence": vigencia.vence if vigencia else None,
                    "garantia_vigente": (
                        vigencia.vigente if vigencia else None
                    ),
                    **self._excepcion_de(vigencia),
                },
            )

    def _excepcion_de(
        self, vigencia: VigenciaGarantiaOrigen | None
    ) -> dict[str, Any]:
        """La excepcion de UN Detalle origen vencido (DEC-IT1-03)."""
        excepcion = vigencia.excepcion if vigencia else None
        return {
            "excepcion_por": self._id(
                "usuario", excepcion.usuario_id if excepcion else None
            ),
            "excepcion_en": excepcion.fecha if excepcion else None,
            "excepcion_motivo": excepcion.motivo if excepcion else None,
        }

    def _detalle_de_origen(self, codigo: str | None) -> UUID | None:
        if codigo is None:
            return None
        origen = self._id_orden_origen()
        fila = (
            self._ej.fila(
                _DETALLE_DE_ORDEN, {"orden": origen, "codigo": codigo}
            )
            if origen
            else None
        )
        if fila is None:
            raise PersistenciaError(
                f"La Orden {self._orden.id} referencia el Detalle de origen "
                f"{codigo}, que no existe."
            )
        return fila.id

    # --- Recepcion -----------------------------------------------------------

    def _recepcion(self, orden_id: UUID) -> None:
        recepcion = self._orden.recepcion
        previa = self._previa.orden.recepcion if self._previa else None
        if recepcion is None:
            if previa is not None:
                self._inmutable("la recepcion (no se borra)")
            return
        guardado = self._checkin_ingreso
        # Con registros, el check-in vigente va a rma.checkin: el del ingreso
        # queda como estaba. Sin registros, es el de los datos.
        if not recepcion.registros_checkin:
            self._checkin_ingreso = recepcion.datos.checkin
        fila = _fila_recepcion(recepcion, self._checkin_ingreso)
        fila_previa = (
            _fila_recepcion(previa, guardado) if previa is not None else None
        )
        cambio = previa is None or fila != fila_previa
        if (
            cambio
            and previa is not None
            and previa.decidida
            and not _solo_correccion_confirmada(
                previa, recepcion, fila_previa, fila
            )
        ):
            self._inmutable("la recepcion ya decidida")
        if cambio:
            self._ej.ejecutar(
                _ACTUALIZAR_RECEPCION if previa else _INSERTAR_RECEPCION,
                {
                    **fila,
                    "orden": orden_id,
                    **{
                        columna: self._id("usuario", fila[columna])
                        for columna in (
                            "registrado_por",
                            "confirmada_por",
                            "no_recibido_por",
                        )
                    },
                },
            )
        self._historia_de_recepcion(orden_id, recepcion, previa)

    def _historia_de_recepcion(
        self,
        orden_id: UUID,
        recepcion: RecepcionEquipo,
        previa: RecepcionEquipo | None,
    ) -> None:
        for posicion, version in self._con_posicion(
            "las versiones de la recepcion",
            previa.versiones_anteriores if previa else [],
            recepcion.versiones_anteriores,
        ):
            self._ej.ejecutar(
                _INSERTAR_VERSION_RECEPCION,
                {
                    "orden": orden_id,
                    "datos": _json(
                        {
                            "equipo": _dominio_json(version.equipo),
                            "datos": _dominio_json(version.datos),
                            # DEC-MI-07: la auditoria de la correccion.
                            "motivo": version.motivo,
                            "cambios": [
                                _dominio_json(c) for c in version.cambios
                            ],
                        }
                    ),
                    "registrado_por": self._id(
                        "usuario", version.registrado_por
                    ),
                    "registrado_en": version.registrado_en,
                    "reemplazado_por": self._id(
                        "usuario", version.reemplazado_por
                    ),
                    "reemplazado_en": version.reemplazado_en,
                    "posicion": posicion,
                },
            )
        for posicion, nota in self._con_posicion(
            "las notas de la recepcion",
            previa.notas if previa else [],
            recepcion.notas,
        ):
            self._ej.ejecutar(
                _INSERTAR_NOTA_RECEPCION,
                {
                    "orden": orden_id,
                    "texto": nota.texto,
                    "interna": nota.interna,
                    "usuario": self._id("usuario", nota.usuario_id),
                    "fecha": nota.fecha,
                    "posicion": posicion,
                },
            )
        for posicion, registro in self._con_posicion(
            "los registros de check-in",
            previa.registros_checkin if previa else [],
            recepcion.registros_checkin,
        ):
            self._ej.ejecutar(
                _INSERTAR_CHECKIN,
                {
                    "orden": orden_id,
                    "realizado": registro.realizado,
                    "usuario": self._id("usuario", registro.usuario_id),
                    "fecha": registro.fecha,
                    "posicion": posicion,
                    "motivo": registro.motivo,
                    "observaciones": registro.observaciones,
                    "resultado": (
                        registro.resultado.value
                        if registro.resultado
                        else None
                    ),
                },
            )

    def _ajustes_garantia_orden(self, orden_id: UUID) -> None:
        """DEC-AJ-93: los ajustes nuevos de la garantia de la Orden."""
        previa = self._previa.orden.garantia if self._previa else None
        garantia = self._orden.garantia
        for posicion, ajuste in self._con_posicion(
            "los ajustes de la garantia de la Orden",
            previa.ajustes if previa else [],
            garantia.ajustes if garantia else [],
        ):
            self._ej.ejecutar(
                _INSERTAR_AJUSTE_ORDEN,
                {
                    "orden": orden_id,
                    "dias_anteriores": ajuste.dias_anteriores,
                    "dias_nuevos": ajuste.dias_nuevos,
                    "motivo": ajuste.motivo,
                    "usuario": self._id("usuario", ajuste.usuario_id),
                    "fecha": ajuste.fecha,
                    "posicion": posicion,
                },
            )

    # --- Fotos, documentos y salida ------------------------------------------

    def _fotos(self, orden_id: UUID) -> None:
        for posicion, foto in self._con_posicion(
            "las fotos",
            self._previa.orden.fotos if self._previa else [],
            self._orden.fotos,
        ):
            self._ej.ejecutar(
                _INSERTAR_FOTO,
                {
                    "codigo": foto.id,
                    "orden": orden_id,
                    "objeto": foto.objeto,
                    "tipo": foto.tipo_contenido,
                    "tamano": foto.tamano_bytes,
                    "nombre": foto.nombre_original,
                    "usuario": self._id("usuario", foto.usuario_id),
                    "fecha": foto.fecha,
                    "posicion": posicion,
                },
            )

    def _documentos_emitidos(self, orden_id: UUID) -> None:
        for posicion, documento in self._con_posicion(
            "los documentos emitidos",
            self._previa.orden.documentos.emitidos if self._previa else [],
            self._orden.documentos.emitidos,
        ):
            reemplaza = documento.reemplaza_a
            if reemplaza is not None and reemplaza not in self._documentos:
                raise PersistenciaError(
                    f"El documento {documento.id} reemplaza a {reemplaza}, "
                    f"que la Orden {self._orden.id} no tiene."
                )
            # DEC-AJ-09: la version de los terminos que imprime (la copia
            # va en el contenido; ``texto_legal_id`` la referencia).
            terminos = getattr(documento.contenido, "terminos", None)
            self._documentos[documento.id] = self._ej.fila(
                _INSERTAR_DOCUMENTO_EMITIDO,
                {
                    "texto_tipo": terminos.tipo.value if terminos else None,
                    "texto_version": terminos.version if terminos else None,
                    "codigo": documento.id,
                    "orden": orden_id,
                    "tipo": documento.tipo.value,
                    "version": documento.version,
                    "fecha": documento.fecha_emision,
                    "usuario": self._id("usuario", documento.usuario_id),
                    "motivo": documento.motivo,
                    "reemplaza": self._documentos.get(reemplaza),
                    "contenido": _json(_dominio_json(documento.contenido)),
                    "posicion": posicion,
                },
            ).id

    def _salida(self, orden_id: UUID) -> None:
        salida = self._orden.entrega or self._orden.devolucion
        previa = (
            self._previa.orden.entrega or self._previa.orden.devolucion
            if self._previa
            else None
        )
        if salida == previa:
            return
        if previa is not None:
            self._inmutable("la salida del equipo")
        self._ej.ejecutar(
            _INSERTAR_SALIDA,
            {
                "orden": orden_id,
                "tipo": salida.tipo.value,
                "entregado_por": self._id("usuario", salida.entregado_por),
                "recibido_por": salida.recibido_por,
                "identificacion": salida.identificacion_receptor,
                # DEC-AJ-09: columnas que ya existian y no se escribian.
                "telefono": salida.telefono_receptor,
                "vinculo": _VINCULO_DE_RETIRO.get(salida.retira_otra_persona),
                "fecha": salida.fecha,
                "observaciones": salida.observaciones,
            },
        )

    # --- Movimientos de insumo (A6) -----------------------------------------

    def _movimientos_de(self, orden_id: UUID) -> None:
        """Solo crecen. Sus insumos se bloquean antes, por ``clave`` (DI-2);
        el trigger del libro aplica el stock y rechaza un disponible
        negativo."""
        nuevos = list(
            self._con_posicion(
                "los movimientos de insumo",
                self._previa.orden.movimientos_insumo if self._previa else [],
                self._orden.movimientos_insumo,
            )
        )
        if not nuevos:
            return
        bloquear_insumos(self._ej, {m.insumo_id for _, m in nuevos})
        accion = self._accion(orden_id)
        for posicion, movimiento in nuevos:
            detalle = movimiento.reparacion_detail_id
            if detalle not in self._detalles:
                raise PersistenciaError(
                    f"El movimiento {movimiento.id} es de un Detalle que la "
                    f"Orden {self._orden.id} no tiene: {detalle}."
                )
            origen = movimiento.movimiento_origen_id
            if origen is not None and origen not in self._movimientos:
                raise PersistenciaError(
                    f"El movimiento {movimiento.id} referencia {origen}, que "
                    f"la Orden {self._orden.id} no tiene."
                )
            self._movimientos[movimiento.id] = self._ej.fila(
                _INSERTAR_MOVIMIENTO,
                {
                    "codigo": movimiento.id,
                    "tipo": movimiento.tipo.value,
                    "insumo": self._id("insumo", movimiento.insumo_id),
                    "cantidad": _escala(
                        movimiento.cantidad, _TRES_DECIMALES, "cantidad"
                    ),
                    "orden": orden_id,
                    "detalle": self._detalles[detalle],
                    "ejecucion": self._ejecucion_de(movimiento.ejecucion_id),
                    "origen": self._movimientos.get(origen),
                    "observacion": movimiento.observacion,
                    "usuario": self._id("usuario", movimiento.usuario_id),
                    "accion": accion,
                    "fecha": movimiento.fecha,
                    "lote": movimiento.lote_id,
                    "posicion": posicion,
                },
            ).id

    def _accion(self, orden_id: UUID) -> UUID:
        """La accion del comando (DA-3): la del primer paso nuevo del
        historial o, sin pasos, un proceso del sistema."""
        previos = self._previa.orden.historial if self._previa else []
        nuevos = self._orden.historial[len(previos) :]
        primero = nuevos[0] if nuevos else None
        return accion_del_comando(
            self._unidad,
            self._ej,
            operacion=primero.referencia_id if primero else "INVENTARIO",
            usuario=self._id("usuario", primero.usuario_id)
            if primero
            else None,
            orden=orden_id,
        )

    # --- Finanzas (A3) -------------------------------------------------------

    def _pagos_de(self, orden_id: UUID) -> None:
        """Los Pagos solo crecen; de uno guardado solo cambia su anulacion,
        una vez (``pago_validar``)."""
        previos = self._previa.orden.resumen_pago.pagos if self._previa else []
        pagos = self._orden.resumen_pago.pagos
        self._exigir_prefijo(
            "los pagos", [p.id for p in previos], [p.id for p in pagos]
        )
        for anterior, pago in zip(previos, pagos):
            if pago == anterior:
                continue
            if (
                anterior.anulacion is not None
                or pago.model_copy(update={"anulacion": None}) != anterior
            ):
                self._inmutable(f"el pago {pago.id}")
            self._ej.ejecutar(
                _ANULAR_PAGO,
                {**self._anulacion(pago), "id": self._pagos[pago.id]},
            )
        for posicion, pago in enumerate(
            pagos[len(previos) :], len(previos) + 1
        ):
            self._pagos[pago.id] = self._ej.fila(
                _INSERTAR_PAGO,
                {
                    **self._anulacion(pago),
                    "codigo": pago.id,
                    "orden": orden_id,
                    "monto": _escala(pago.monto, _DOS_DECIMALES, "importe"),
                    "tipo": pago.tipo_pago.value,
                    "medio": self._id("medio_pago", pago.metodo),
                    "referencia": pago.referencia,
                    "usuario": self._id("usuario", pago.usuario_id),
                    "fecha": pago.fecha,
                    "operacion": pago.operacion_id,
                    "posicion": posicion,
                    "recargo_porcentaje": _escala(
                        pago.recargo_porcentaje, _DOS_DECIMALES, "recargo"
                    ),
                    "recargo_importe": _escala(
                        pago.recargo_importe, _DOS_DECIMALES, "recargo"
                    ),
                    "recargo_distribucion": _json(
                        [
                            {
                                "detalle_id": a.detalle_id,
                                "importe": str(a.importe),
                            }
                            for a in pago.recargo_distribucion
                        ]
                    ),
                },
            ).id

    def _anulacion(self, pago: Pago) -> dict[str, Any]:
        anulacion = pago.anulacion
        return {
            "anulado_por": self._id(
                "usuario", anulacion.usuario_id if anulacion else None
            ),
            "anulado_en": anulacion.fecha if anulacion else None,
            "anulacion_motivo": anulacion.motivo if anulacion else None,
        }

    def _pago_de(self, codigo: str | None) -> UUID | None:
        if codigo is None:
            return None
        if codigo not in self._pagos:
            raise PersistenciaError(
                f"La Orden {self._orden.id} referencia el pago {codigo}, que "
                "no tiene."
            )
        return self._pagos[codigo]

    def _devoluciones(self, orden_id: UUID) -> None:
        for posicion, devolucion in self._con_posicion(
            "las devoluciones de dinero",
            self._previa.orden.resumen_pago.devoluciones
            if self._previa
            else [],
            self._orden.resumen_pago.devoluciones,
        ):
            self._ej.ejecutar(
                _INSERTAR_DEVOLUCION_DINERO,
                {
                    "codigo": devolucion.id,
                    "orden": orden_id,
                    "pago": self._pago_de(devolucion.pago_id),
                    "monto": _escala(
                        devolucion.monto, _DOS_DECIMALES, "importe"
                    ),
                    "medio": self._id("medio_pago", devolucion.medio),
                    "motivo": devolucion.motivo,
                    "referencia": devolucion.referencia,
                    "usuario": self._id("usuario", devolucion.usuario_id),
                    "fecha": devolucion.fecha,
                    "operacion": devolucion.operacion_id,
                    "posicion": posicion,
                    "recargo_importe": _escala(
                        devolucion.recargo_importe, _DOS_DECIMALES, "recargo"
                    ),
                },
            )

    def _checklists(self, orden_id: UUID) -> None:
        """DC12: checklists y confirmaciones de faltantes solo crecen."""
        previa = self._previa.orden if self._previa else None
        for posicion, registro in self._con_posicion(
            "los checklists de recepcion",
            previa.checklists_recepcion if previa else [],
            self._orden.checklists_recepcion,
        ):
            self._ej.ejecutar(
                _INSERTAR_CHECKLIST,
                {
                    "orden": orden_id,
                    "posicion": posicion,
                    "tipo": registro.tipo_equipo_id,
                    "nombre": registro.tipo_equipo_nombre,
                    "respuestas": json.dumps(
                        [
                            r.model_dump(mode="json")
                            for r in registro.respuestas
                        ]
                    ),
                    "sin_registrar": registro.sin_registrar,
                    "usuario": self._id("usuario", registro.usuario_id),
                    "fecha": registro.fecha,
                    "motivo": registro.motivo,
                },
            )
        for posicion, confirmacion in self._con_posicion(
            "las confirmaciones de informacion faltante",
            previa.confirmaciones_informacion_faltante if previa else [],
            self._orden.confirmaciones_informacion_faltante,
        ):
            self._ej.ejecutar(
                _INSERTAR_CONFIRMACION_FALTANTE,
                {
                    "orden": orden_id,
                    "posicion": posicion,
                    "faltantes": confirmacion.faltantes,
                    "usuario": self._id("usuario", confirmacion.usuario_id),
                    "fecha": confirmacion.fecha,
                },
            )

    def _edicion_administrativa(self, orden_id: UUID) -> None:
        """REQ023: la edicion nueva (a lo sumo una por guardado). Registrada
        en esta transaccion, es la que habilita el override en la base
        (``rma.override_vigente``)."""
        nuevas = list(
            self._con_posicion(
                "las ediciones administrativas",
                self._previa.orden.ediciones_administrativas,
                self._orden.ediciones_administrativas,
            )
        )
        if not nuevas:
            return
        if len(nuevas) > 1:
            raise PersistenciaError(
                "Un guardado registra a lo sumo una edicion administrativa."
            )
        ((posicion, edicion),) = nuevas
        fila = self._ej.fila(
            _INSERTAR_EDICION,
            {
                "codigo": edicion.id,
                "orden": orden_id,
                "usuario": self._id("usuario", edicion.usuario_id),
                "rol": edicion.rol.value if edicion.rol else None,
                "motivo": edicion.motivo,
                "version_anterior": edicion.version_anterior,
                "version_nueva": edicion.version_nueva,
                "cambios": json.dumps(
                    [c.model_dump(mode="json") for c in edicion.cambios],
                    ensure_ascii=False,
                ),
                "referencias": json.dumps(edicion.referencias),
                "fecha": edicion.fecha,
                "posicion": posicion,
            },
        )
        self._edicion_id = fila.id

    def _reclasificacion_nueva(self):
        """REQ025 (DEC-AJ-101): la reclasificacion que agrega este guardado,
        o ``None``. A lo sumo una por Orden, de Garantia RMA a Cliente
        Externo, y la lista anterior se conserva."""
        previas = self._previa.orden.reclasificaciones if self._previa else []
        nuevas = self._exigir_prefijo(
            "las reclasificaciones", previas, self._orden.reclasificaciones
        )
        if not nuevas:
            return None
        if previas or len(nuevas) > 1:
            raise PersistenciaError(
                f"La Orden {self._orden.id} se reclasifica una sola vez."
            )
        (reclasificacion,) = nuevas
        if (
            self._previa is None
            or self._previa.orden.origen.value
            != reclasificacion.origen_anterior
            or self._orden.origen.value != reclasificacion.origen_nuevo
        ):
            raise PersistenciaError(
                f"La reclasificacion de la Orden {self._orden.id} no "
                "coincide con su origen."
            )
        return reclasificacion

    def _reclasificaciones(self, orden_id: UUID) -> None:
        """REQ025: inserta la reclasificacion nueva, si la hay."""
        reclasificacion = self._reclasificacion_nueva()
        if reclasificacion is None:
            return
        self._ej.ejecutar(
            _INSERTAR_RECLASIFICACION,
            {
                "codigo": reclasificacion.id,
                "orden": orden_id,
                "origen_anterior": reclasificacion.origen_anterior,
                "origen_nuevo": reclasificacion.origen_nuevo,
                "usuario": self._id("usuario", reclasificacion.usuario_id),
                "motivo": reclasificacion.motivo,
                "detalles": json.dumps(reclasificacion.detalles_cancelados),
                "es_garantia": reclasificacion.es_garantia,
                "fecha": reclasificacion.fecha,
            },
        )

    def _correcciones_entrega(self, orden_id: UUID) -> None:
        """REQ023 (16.7): las correcciones de la entrega solo crecen, y solo
        dentro de la edicion que se esta guardando."""
        nuevas = list(
            self._con_posicion(
                "las correcciones de la entrega",
                (
                    self._previa.orden.correcciones_entrega
                    if self._previa
                    else []
                ),
                self._orden.correcciones_entrega,
            )
        )
        for posicion, correccion in nuevas:
            if getattr(self, "_edicion_id", None) is None:
                raise PersistenciaError(
                    "Una correccion de la entrega exige su edicion "
                    "administrativa en el mismo guardado."
                )
            self._ej.ejecutar(
                _INSERTAR_CORRECCION_ENTREGA,
                {
                    "codigo": correccion.id,
                    "orden": orden_id,
                    "edicion": self._edicion_id,
                    "fecha_efectiva": correccion.fecha_efectiva,
                    "recibido_por": correccion.recibido_por,
                    "identificacion": correccion.identificacion_receptor,
                    "telefono": correccion.telefono_receptor,
                    "otra_persona": correccion.retira_otra_persona,
                    "observaciones": correccion.observaciones,
                    "motivo": correccion.motivo,
                    "usuario": self._id("usuario", correccion.usuario_id),
                    "fecha": correccion.fecha,
                    "posicion": posicion,
                },
            )

    def _correcciones_equipo(self, orden_id: UUID) -> None:
        """DEC-MI-11: las correcciones de la vinculacion solo crecen."""
        for posicion, correccion in self._con_posicion(
            "las correcciones del Equipo",
            self._previa.orden.correcciones_equipo if self._previa else [],
            self._orden.correcciones_equipo,
        ):
            self._ej.ejecutar(
                _INSERTAR_CORRECCION_EQUIPO,
                {
                    "orden": orden_id,
                    "anterior": correccion.equipo_anterior_id,
                    "nuevo": correccion.equipo_nuevo_id,
                    "motivo": correccion.motivo,
                    "usuario": self._id("usuario", correccion.usuario_id),
                    "fecha": correccion.fecha,
                    "posicion": posicion,
                },
            )

    def _comunicaciones(self, orden_id: UUID) -> None:
        """DEC-MI-08: los intentos solo crecen; cada uno admite una sola
        confirmacion manual, que despues no cambia."""
        previas = self._previa.orden.comunicaciones if self._previa else []
        nuevas = self._orden.comunicaciones

        def sin_confirmar(comunicacion):
            return comunicacion.model_copy(update={"confirmacion": None})

        if len(nuevas) < len(previas) or any(
            sin_confirmar(antes) != sin_confirmar(ahora)
            or (
                antes.confirmacion is not None
                and antes.confirmacion != ahora.confirmacion
            )
            for antes, ahora in zip(previas, nuevas, strict=False)
        ):
            self._inmutable("las comunicaciones")
        for posicion, comunicacion in enumerate(
            nuevas[len(previas) :], len(previas) + 1
        ):
            self._ej.ejecutar(
                _INSERTAR_COMUNICACION,
                {
                    "orden": orden_id,
                    "codigo": comunicacion.id,
                    "plantilla": comunicacion.plantilla_codigo,
                    "finalidad": comunicacion.finalidad.value,
                    "canal": comunicacion.canal.value,
                    "destinatario": comunicacion.destinatario,
                    "mensaje": comunicacion.mensaje,
                    "usuario": self._id("usuario", comunicacion.usuario_id),
                    "fecha": comunicacion.fecha,
                    "posicion": posicion,
                },
            )
        for indice, comunicacion in enumerate(nuevas):
            confirmacion = comunicacion.confirmacion
            ya = indice < len(previas) and previas[indice].confirmacion
            if confirmacion is None or ya:
                continue
            self._ej.ejecutar(
                _INSERTAR_CONFIRMACION_COMUNICACION,
                {
                    "orden": orden_id,
                    "codigo": comunicacion.id,
                    "enviado": confirmacion.enviado,
                    "nota": confirmacion.nota,
                    "usuario": self._id("usuario", confirmacion.usuario_id),
                    "fecha": confirmacion.fecha,
                },
            )

    def _seguimientos_retiro(self, orden_id: UUID) -> None:
        """DEC-MI-14: los seguimientos del retiro solo crecen."""
        for posicion, seguimiento in self._con_posicion(
            "los seguimientos del retiro",
            self._previa.orden.seguimientos_retiro if self._previa else [],
            self._orden.seguimientos_retiro,
        ):
            self._ej.ejecutar(
                _INSERTAR_SEGUIMIENTO_RETIRO,
                {
                    "orden": orden_id,
                    "nota": seguimiento.nota,
                    "canal": seguimiento.canal,
                    "usuario": self._id("usuario", seguimiento.usuario_id),
                    "fecha": seguimiento.fecha,
                    "posicion": posicion,
                },
            )

    def _id_descuento(self, orden_id: UUID, codigo: str) -> UUID:
        """El uuid de un registro de ajuste de esta Orden (DEC-AJ-10)."""
        if codigo not in self._uuids_descuento:
            fila = self._ej.fila(
                _ID_DESCUENTO, {"orden": orden_id, "codigo": codigo}
            )
            if fila is None:
                raise PersistenciaError(
                    f"La Orden {self._orden.id} referencia el ajuste "
                    f"{codigo}, que no tiene."
                )
            self._uuids_descuento[codigo] = fila.id
        return self._uuids_descuento[codigo]

    def _reversion(self, registro) -> dict[str, Any]:
        reversion = registro.reversion
        return {
            "revertido_por": (
                self._id("usuario", reversion.usuario_id)
                if reversion
                else None
            ),
            "revertido_en": reversion.fecha if reversion else None,
            "reversion_motivo": reversion.motivo if reversion else None,
        }

    def _descuentos(self, orden_id: UUID) -> None:
        """Los registros solo crecen; de uno guardado solo se completa su
        reversion, una vez (``descuento_validar``, DEC-AJ-10)."""
        previos = self._previa.orden.descuentos if self._previa else []
        registros = self._orden.descuentos
        self._exigir_prefijo(
            "los descuentos",
            [r.id for r in previos],
            [r.id for r in registros],
        )
        for anterior, registro in zip(previos, registros):
            if registro == anterior:
                continue
            if (
                anterior.reversion is not None
                or registro.model_copy(update={"reversion": None}) != anterior
            ):
                self._inmutable(f"los descuentos (ajuste {registro.id})")
            self._ej.ejecutar(
                _REVERTIR_DESCUENTO,
                {
                    **self._reversion(registro),
                    "id": self._id_descuento(orden_id, registro.id),
                },
            )
        for posicion, registro in enumerate(
            registros[len(previos) :], len(previos) + 1
        ):
            self._uuids_descuento[registro.id] = self._ej.fila(
                _INSERTAR_DESCUENTO,
                {
                    **self._reversion(registro),
                    "orden": orden_id,
                    "tipo": registro.tipo.value if registro.tipo else None,
                    "valor": _escala_o_nada(registro.valor, "descuento"),
                    "motivo": registro.motivo,
                    "usuario": self._id("usuario", registro.usuario_id),
                    "fecha": registro.fecha,
                    "posicion": posicion,
                    "clase": registro.clase.value,
                    "detalle": (
                        self._detalles[registro.detalle_id]
                        if registro.detalle_id
                        else None
                    ),
                    "codigo": registro.id,
                    "precio_original": _escala_o_nada(
                        registro.precio_original, "importe"
                    ),
                    "importe_aplicado": _escala_o_nada(
                        registro.importe_aplicado, "importe"
                    ),
                    "precio_final": _escala_o_nada(
                        registro.precio_final, "importe"
                    ),
                    "corrige_a": (
                        self._id_descuento(orden_id, registro.corrige_a)
                        if registro.corrige_a
                        else None
                    ),
                },
            ).id

    def _recalculos_ajuste(self, orden_id: UUID) -> None:
        for posicion, recalculo in self._con_posicion(
            "los recalculos de ajustes",
            self._previa.orden.recalculos_ajuste if self._previa else [],
            self._orden.recalculos_ajuste,
        ):
            self._ej.ejecutar(
                _INSERTAR_RECALCULO_AJUSTE,
                {
                    "orden": orden_id,
                    "descuento": self._id_descuento(
                        orden_id, recalculo.ajuste_id
                    ),
                    "causa": recalculo.causa.value,
                    "detalle": (
                        self._detalles[recalculo.detalle_id]
                        if recalculo.detalle_id
                        else None
                    ),
                    "precio_anterior": _escala_o_nada(
                        recalculo.precio_anterior, "importe"
                    ),
                    "precio_nuevo": _escala_o_nada(
                        recalculo.precio_nuevo, "importe"
                    ),
                    "importe_anterior": _escala_o_nada(
                        recalculo.importe_anterior, "importe"
                    ),
                    "importe_nuevo": _escala_o_nada(
                        recalculo.importe_nuevo, "importe"
                    ),
                    "usuario": self._id("usuario", recalculo.usuario_id),
                    "fecha": recalculo.fecha,
                    "posicion": posicion,
                },
            )

    # --- Detalles ------------------------------------------------------------

    def _todos_los_detalles(self, orden_id: UUID) -> None:
        previos = (
            {d.id: d for d in self._previa.orden.reparaciones_detail}
            if self._previa
            else {}
        )
        codigos = [d.id for d in self._orden.reparaciones_detail]
        self._exigir_prefijo("los Detalles", list(previos), codigos)
        for detalle in self._orden.reparaciones_detail:
            anterior = previos.get(detalle.id)
            if anterior is None:
                self._detalles[detalle.id] = self._ej.fila(
                    _INSERTAR_DETALLE, self._fila_detalle(detalle, orden_id)
                ).id
                self._versiones[detalle.id] = []
            elif self._columnas_detalle(detalle) != self._columnas_detalle(
                anterior
            ):
                self._ej.ejecutar(
                    _ACTUALIZAR_DETALLE,
                    {
                        **self._fila_detalle(detalle, orden_id),
                        "id": self._detalles[detalle.id],
                    },
                )
            self._versiones_de(detalle, anterior)
            self._decisiones(detalle, anterior)
            self._ajustes(detalle, anterior)
            self._piezas(detalle, anterior)

    @staticmethod
    def _columnas_detalle(detalle: ReparacionDetail) -> tuple:
        return (
            detalle.estado,
            detalle.condicion,
            detalle.control_estado,
            detalle.control_usuario_id,
            detalle.control_fecha,
            detalle.control_observaciones,
            detalle.garantia_dias,
            detalle.garantia_dias_sugerida,
            detalle.detalle_origen_id,
            detalle.observaciones,
            detalle.cancelacion,
            detalle.solicitud_desistimiento,
            detalle.origen_diagnostico,
            detalle.garantia_con_checkin,
            detalle.garantia_sin_checkin,
            detalle.politica_garantia_rma,
            detalle.registrado_por_correccion,
        )

    def _fila_detalle(
        self, detalle: ReparacionDetail, orden_id: UUID
    ) -> dict[str, Any]:
        cancelacion = detalle.cancelacion
        solicitud = detalle.solicitud_desistimiento
        return {
            "orden": orden_id,
            "codigo": detalle.id,
            "estado": detalle.estado.value,
            "condicion": detalle.condicion.value,
            "control_estado": detalle.control_estado.value,
            "control_usuario_id": self._id(
                "usuario", detalle.control_usuario_id
            ),
            "control_en": detalle.control_fecha,
            "control_observaciones": detalle.control_observaciones,
            "garantia_dias": detalle.garantia_dias,
            "garantia_dias_sugerida": detalle.garantia_dias_sugerida,
            "garantia_con_checkin": detalle.garantia_con_checkin,
            "garantia_sin_checkin": detalle.garantia_sin_checkin,
            "politica_garantia_rma": (
                detalle.politica_garantia_rma.value
                if detalle.politica_garantia_rma
                else None
            ),
            "detalle_origen_id": self._detalle_de_origen(
                detalle.detalle_origen_id
            ),
            # REQ023 (T-02): solo al insertarlo; despues no cambia.
            "registrado_por_correccion": detalle.registrado_por_correccion,
            "observaciones": detalle.observaciones,
            "cancelacion_origen": (
                cancelacion.origen.value if cancelacion else None
            ),
            "cancelacion_motivo": cancelacion.motivo if cancelacion else None,
            "cancelado_por": self._id(
                "usuario", cancelacion.usuario_id if cancelacion else None
            ),
            "cancelado_en": cancelacion.fecha if cancelacion else None,
            "desistimiento_solicitado_por": self._id(
                "usuario", solicitud.usuario_id if solicitud else None
            ),
            "desistimiento_solicitado_en": (
                solicitud.fecha if solicitud else None
            ),
            "desistimiento_motivo": solicitud.motivo if solicitud else None,
            "desistimiento_canal": (
                solicitud.canal.value if solicitud else None
            ),
            "origen_diagnostico": (
                detalle.origen_diagnostico.value
                if detalle.origen_diagnostico
                else None
            ),
        }

    def _versiones_de(
        self, detalle: ReparacionDetail, anterior: ReparacionDetail | None
    ) -> None:
        """La version k es la definicion k; quien y cuando la reemplazo, y
        con que garantia quedo, se guardan en la k+1 (inmutables)."""
        anteriores = detalle.definiciones_anteriores
        guardadas = len(self._versiones[detalle.id])
        if anterior is not None:
            previas = anterior.definiciones_anteriores
            self._exigir_prefijo(
                f"las definiciones anteriores de {detalle.id}",
                previas,
                anteriores,
            )
            if len(anteriores) == len(previas):
                if _definicion(detalle) != _definicion(anterior):
                    self._inmutable(
                        f"la definicion vigente de {detalle.id} sin una "
                        "version nueva"
                    )
                return
            # La vigente guardada paso a ser la anterior agregada.
            reemplazada = anteriores[len(previas)]
            if (
                reemplazada.tipo_reparacion_id,
                reemplazada.precio,
                reemplazada.puntaje,
            ) != _definicion(anterior)[:3]:
                self._inmutable(
                    f"la definicion reemplazada de {detalle.id} no es la que "
                    "estaba vigente"
                )
        for numero in range(guardadas + 1, len(anteriores) + 2):
            if numero <= len(anteriores):
                definicion = anteriores[numero - 1]
                tipo = definicion.tipo_reparacion_id
                valores = (None, definicion.precio, definicion.puntaje)
                garantia = definicion.garantia_dias
            else:
                definicion = detalle
                tipo = detalle.tipo_reparacion_id
                valores = (
                    detalle.descripcion,
                    detalle.precio,
                    detalle.puntaje,
                )
                garantia = detalle.garantia_dias
            reemplazo = anteriores[numero - 2] if numero >= 2 else None
            ids = self._versiones[detalle.id]
            ids.append(
                self._ej.fila(
                    _INSERTAR_VERSION,
                    {
                        "detalle": self._detalles[detalle.id],
                        "numero": numero,
                        "tipo": self._id("tipo_reparacion", tipo),
                        "descripcion": valores[0],
                        "precio": _escala(
                            valores[1], _DOS_DECIMALES, "precio"
                        ),
                        "puntaje": valores[2],
                        "garantia_dias": garantia,
                        "definida_por": self._id(
                            "usuario",
                            reemplazo.usuario_id if reemplazo else None,
                        ),
                        "definida_en": (
                            reemplazo.reemplazada_en
                            if reemplazo
                            else self._orden.created_at
                        ),
                        "garantia_dias_reemplazada": (
                            reemplazo.garantia_dias if reemplazo else None
                        ),
                        "reemplaza_a": ids[-1] if ids else None,
                        **self._copia_de_precio(definicion),
                    },
                ).id
            )

    def _copia_de_precio(self, definicion) -> dict:
        """DEC-AJ-12: la copia del trabajo de una definicion (vigente o
        anterior): nombre, modelo, origen del precio, motivo y quien y
        cuando lo definio."""
        origen = definicion.origen_precio
        return {
            "nombre_trabajo": definicion.nombre_trabajo,
            "modelo_equipo": self._id(
                "modelo_equipo", definicion.modelo_equipo_id
            ),
            "origen_precio": origen.value if origen else None,
            "precio_motivo": definicion.precio_motivo,
            "precio_definido_por": self._id(
                "usuario", definicion.precio_definido_por
            ),
            "precio_definido_en": definicion.precio_definido_en,
            "solo_precio": definicion.solo_precio,
        }

    def _decisiones(
        self, detalle: ReparacionDetail, anterior: ReparacionDetail | None
    ) -> None:
        previas = anterior.autorizaciones if anterior else []
        nuevas = self._exigir_prefijo(
            f"las decisiones del cliente de {detalle.id}",
            previas,
            detalle.autorizaciones,
        )
        versiones = self._versiones[detalle.id]
        for posicion, decision in enumerate(nuevas, len(previas) + 1):
            if not 1 <= decision.version_definicion <= len(versiones):
                raise PersistenciaError(
                    f"La decision del cliente de {detalle.id} es de la "
                    f"version {decision.version_definicion}, que no existe."
                )
            self._ej.ejecutar(
                _INSERTAR_DECISION,
                {
                    "version": versiones[decision.version_definicion - 1],
                    "resultado": decision.resultado.value,
                    "canal": decision.canal.value if decision.canal else None,
                    "usuario": self._id("usuario", decision.usuario_id),
                    "fecha": decision.fecha,
                    "observaciones": decision.observaciones,
                    "posicion": posicion,
                    "origen": decision.origen.value,
                },
            )

    def _ajustes(
        self, detalle: ReparacionDetail, anterior: ReparacionDetail | None
    ) -> None:
        previos = anterior.ajustes_garantia if anterior else []
        nuevos = self._exigir_prefijo(
            f"los ajustes de garantia de {detalle.id}",
            previos,
            detalle.ajustes_garantia,
        )
        for posicion, ajuste in enumerate(nuevos, len(previos) + 1):
            self._ej.ejecutar(
                _INSERTAR_AJUSTE,
                {
                    "detalle": self._detalles[detalle.id],
                    "dias_anteriores": ajuste.dias_anteriores,
                    "dias_nuevos": ajuste.dias_nuevos,
                    "motivo": ajuste.motivo,
                    "usuario": self._id("usuario", ajuste.usuario_id),
                    "fecha": ajuste.fecha,
                    "posicion": posicion,
                },
            )

    def _piezas(
        self, detalle: ReparacionDetail, anterior: ReparacionDetail | None
    ) -> None:
        """DEC-AJ-14: las elecciones de pieza solo crecen."""
        previas = anterior.piezas if anterior else []
        nuevas = self._exigir_prefijo(
            f"las piezas elegidas de {detalle.id}", previas, detalle.piezas
        )
        for posicion, eleccion in enumerate(nuevas, len(previas) + 1):
            self._ej.ejecutar(
                _INSERTAR_PIEZA,
                {
                    "codigo": eleccion.id,
                    "detalle": self._detalles[detalle.id],
                    "posicion": posicion,
                    "requisito": eleccion.requisito_id,
                    "adicional": eleccion.adicional,
                    "fuera": eleccion.fuera_de_compatibilidad,
                    "tipo": self._id(
                        "tipo_reparacion", eleccion.tipo_reparacion_id
                    ),
                    "categoria": eleccion.categoria_id,
                    "cantidad": _escala(
                        eleccion.cantidad, _TRES_DECIMALES, "cantidad"
                    ),
                    "insumo": self._id("insumo", eleccion.insumo_id),
                    "causa": eleccion.causa.value,
                    "no_verificada": eleccion.compatibilidad_no_verificada,
                    "modelo": self._id(
                        "modelo_equipo", eleccion.modelo_equipo_id
                    ),
                    "motivo": eleccion.motivo,
                    "usuario": self._id("usuario", eleccion.usuario_id),
                    "fecha": eleccion.fecha,
                    "reemplaza": eleccion.reemplaza_a,
                },
            )

    def _todas_las_evaluaciones(self) -> None:
        """BR-REP-035: las evaluaciones tecnicas solo crecen."""
        previos = (
            {
                d.id: d.evaluaciones
                for d in self._previa.orden.reparaciones_detail
            }
            if self._previa
            else {}
        )
        for detalle in self._orden.reparaciones_detail:
            anteriores = previos.get(detalle.id, [])
            nuevas = self._exigir_prefijo(
                f"las evaluaciones de {detalle.id}",
                anteriores,
                detalle.evaluaciones,
            )
            for posicion, evaluacion in enumerate(nuevas, len(anteriores) + 1):
                self._ej.ejecutar(
                    _INSERTAR_EVALUACION,
                    {
                        "detalle": self._detalles[detalle.id],
                        "version": evaluacion.version_definicion,
                        "resultado": evaluacion.resultado.value,
                        "usuario": self._id("usuario", evaluacion.usuario_id),
                        "fecha": evaluacion.fecha,
                        "observaciones": evaluacion.observaciones,
                        "posicion": posicion,
                    },
                )

    def _todos_los_controles(self) -> None:
        previos = (
            {d.id: d.controles for d in self._previa.orden.reparaciones_detail}
            if self._previa
            else {}
        )
        for detalle in self._orden.reparaciones_detail:
            anteriores = previos.get(detalle.id, [])
            nuevos = self._exigir_prefijo(
                f"los controles de {detalle.id}", anteriores, detalle.controles
            )
            for posicion, control in enumerate(nuevos, len(anteriores) + 1):
                self._ej.ejecutar(
                    _INSERTAR_CONTROL,
                    {
                        "detalle": self._detalles[detalle.id],
                        "ejecucion": self._ejecucion_de(control.ejecucion_id),
                        "resultado": control.resultado.value,
                        "usuario": self._id("usuario", control.usuario_id),
                        "fecha": control.fecha,
                        "observaciones": control.observaciones,
                        "posicion": posicion,
                    },
                )

    # --- Tomas y ejecuciones -------------------------------------------------

    def _todas_las_tomas(self, orden_id: UUID) -> None:
        previas = (
            {t.id: t for t in self._previa.orden.tomas} if self._previa else {}
        )
        self._exigir_prefijo(
            "las tomas", list(previas), [t.id for t in self._orden.tomas]
        )
        for posicion, toma in enumerate(self._orden.tomas, 1):
            anterior = previas.get(toma.id)
            valores = {
                "estado": toma.estado.value,
                "fin": toma.fin,
                "liberada_por": self._id("usuario", toma.liberada_por),
                "motivo": toma.motivo_liberacion,
            }
            if anterior is None:
                self._tomas[toma.id] = self._ej.fila(
                    _INSERTAR_TOMA,
                    {
                        **valores,
                        "codigo": toma.id,
                        "orden": orden_id,
                        "usuario": self._id("usuario", toma.usuario_id),
                        "mesa": self._id("mesa_trabajo", toma.estacion_id),
                        "inicio": toma.inicio,
                        "posicion": posicion,
                    },
                ).id
            elif toma != anterior:
                if (toma.usuario_id, toma.estacion_id, toma.inicio) != (
                    anterior.usuario_id,
                    anterior.estacion_id,
                    anterior.inicio,
                ):
                    self._inmutable(f"el inicio de la toma {toma.id}")
                self._ej.ejecutar(
                    _ACTUALIZAR_TOMA, {**valores, "id": self._tomas[toma.id]}
                )

    def _todas_las_ejecuciones(self, orden_id: UUID) -> None:
        previas = (
            {e.id: e for e in self._previa.orden.ejecuciones}
            if self._previa
            else {}
        )
        self._exigir_prefijo(
            "las ejecuciones",
            list(previas),
            [e.id for e in self._orden.ejecuciones],
        )
        for posicion, ejecucion in enumerate(self._orden.ejecuciones, 1):
            anterior = previas.get(ejecucion.id)
            valores = {
                "estado": ejecucion.estado.value,
                "fin": ejecucion.fin,
                "observaciones": ejecucion.observaciones,
                "motivo_interrupcion": ejecucion.motivo_interrupcion,
                "motivo_redefinicion": ejecucion.motivo_redefinicion,
                "estado_trabajo": ejecucion.estado_trabajo,
                "reversible": ejecucion.reversible,
            }
            if anterior is None:
                detalle = ejecucion.reparacion_detail_id
                if detalle not in self._detalles:
                    raise PersistenciaError(
                        f"La Ejecucion {ejecucion.id} es de un Detalle que la "
                        f"Orden {self._orden.id} no tiene: {detalle}."
                    )
                self._ejecuciones[ejecucion.id] = self._ej.fila(
                    _INSERTAR_EJECUCION,
                    {
                        **valores,
                        "codigo": ejecucion.id,
                        "orden": orden_id,
                        "detalle": self._detalles[detalle],
                        "version": self._versiones[detalle][-1],
                        "toma": self._toma_de(ejecucion.toma_orden_id),
                        "usuario": self._id("usuario", ejecucion.usuario_id),
                        "inicio": ejecucion.inicio,
                        "posicion": posicion,
                    },
                ).id
            else:
                fijos = ("reparacion_detail_id", "toma_orden_id", "usuario_id")
                if any(
                    getattr(ejecucion, campo) != getattr(anterior, campo)
                    for campo in (*fijos, "inicio")
                ):
                    self._inmutable(
                        f"el inicio de la Ejecucion {ejecucion.id}"
                    )
                cambio = valores != {
                    "estado": anterior.estado.value,
                    "fin": anterior.fin,
                    "observaciones": anterior.observaciones,
                    "motivo_interrupcion": anterior.motivo_interrupcion,
                    "motivo_redefinicion": anterior.motivo_redefinicion,
                    "estado_trabajo": anterior.estado_trabajo,
                    "reversible": anterior.reversible,
                }
                if cambio:
                    if anterior.estado.value != "EN_PROGRESO":
                        self._inmutable(
                            f"la Ejecucion terminada {ejecucion.id}"
                        )
                    self._ej.ejecutar(
                        _ACTUALIZAR_EJECUCION,
                        {**valores, "id": self._ejecuciones[ejecucion.id]},
                    )
            previos = anterior.insumos_utilizados if anterior else []
            nuevos = self._exigir_prefijo(
                f"los insumos utilizados de {ejecucion.id}",
                previos,
                ejecucion.insumos_utilizados,
            )
            for orden_insumo, insumo in enumerate(nuevos, len(previos) + 1):
                self._ej.ejecutar(
                    _INSERTAR_INSUMO_UTILIZADO,
                    {
                        "ejecucion": self._ejecuciones[ejecucion.id],
                        "insumo": self._id("insumo", insumo.insumo_id),
                        # Todo lo que salio (utilizado + desperdicio): la
                        # columna conserva su sentido y su CHECK > 0, y la
                        # version anterior puede leerla (vuelta atras).
                        "cantidad": _escala(
                            insumo.cantidad + insumo.desperdicio,
                            _TRES_DECIMALES,
                            "cantidad",
                        ),
                        "posicion": orden_insumo,
                        "desperdicio": _escala(
                            insumo.desperdicio, _TRES_DECIMALES, "desperdicio"
                        ),
                        "lote": insumo.lote_id,
                    },
                )

    def _toma_de(self, codigo: str) -> UUID:
        if codigo not in self._tomas:
            raise PersistenciaError(
                f"La Orden {self._orden.id} referencia la toma {codigo}, que "
                "no tiene."
            )
        return self._tomas[codigo]

    def _ejecucion_de(self, codigo: str | None) -> UUID | None:
        if codigo is None:
            return None
        if codigo not in self._ejecuciones:
            raise PersistenciaError(
                f"La Orden {self._orden.id} referencia la Ejecucion {codigo}, "
                "que no tiene."
            )
        return self._ejecuciones[codigo]

    # --- Historial -----------------------------------------------------------

    def _historial(self, orden_id: UUID) -> None:
        previos = self._previa.orden.historial if self._previa else []
        nuevos = self._exigir_prefijo(
            "el historial", previos, self._orden.historial
        )
        if not nuevos:
            return
        equivalencias = self._equivalencias
        accion = self._accion(orden_id)
        eventos = []
        for paso in nuevos:
            tipo_referencia = paso.tipo_referencia.value
            tipo_evento = equivalencias.get(
                (tipo_referencia, paso.referencia_id, paso.accion)
            ) or equivalencias.get((tipo_referencia, paso.referencia_id, None))
            if tipo_evento is None:
                raise PersistenciaError(
                    f"El paso {paso.referencia_id} ({paso.accion}) del "
                    f"historial de {self._orden.id} no tiene equivalencia "
                    "en rma.equivalencia_historial."
                )
            detalle = paso.reparacion_detail_id
            if detalle is not None and detalle not in self._detalles:
                raise PersistenciaError(
                    f"El historial de {self._orden.id} referencia el Detalle "
                    f"{detalle}, que la Orden no tiene."
                )
            eventos.append(
                {
                    "orden": orden_id,
                    "tipo_evento": tipo_evento,
                    "accion": accion,
                    "fecha": paso.fecha,
                    "responsable": "USUARIO" if paso.usuario_id else "SISTEMA",
                    "usuario": self._id("usuario", paso.usuario_id),
                    "rol": paso.rol.value if paso.rol else None,
                    "detalle": self._detalles.get(detalle)
                    if detalle
                    else None,
                    "ejecucion": self._ejecucion_de(paso.ejecucion_id),
                    "pago": self._pago_de(paso.pago_id),
                    "observacion": paso.observacion,
                    "tipo_referencia": tipo_referencia,
                    "referencia_id": paso.referencia_id,
                    "accion_historial": paso.accion,
                }
            )
        # En orden, en un solo envio: la secuencia sigue al historial.
        self._ej.ejecutar_lote(_INSERTAR_EVENTO, eventos)


# REQ017 (F1): lo unico de ``rma.recepcion`` que cambia con la recepcion ya
# confirmada (migracion 20261215000100). La version anterior queda en
# ``rma.recepcion_version``; la decision de custodia no cambia.
_RECEPCION_CORREGIBLE_CONFIRMADA = frozenset(
    {"estado_fisico", "observaciones"}
)


def _solo_correccion_confirmada(
    previa: RecepcionEquipo,
    recepcion: RecepcionEquipo,
    fila_previa: dict[str, Any],
    fila: dict[str, Any],
) -> bool:
    """La recepcion confirmada cambia solo en lo que se corrige despues de
    confirmar (``corregir_datos_ingreso``), y solo con la version anterior
    auditada (motivo y cambios) en la misma escritura: un cambio sin version
    sigue siendo una alteracion de la recepcion decidida. Una no recibida no
    cambia."""
    if not previa.confirmada:
        return False
    nuevas = recepcion.versiones_anteriores[len(previa.versiones_anteriores) :]
    if not any(version.motivo for version in nuevas):
        return False
    return all(
        fila[columna] == fila_previa[columna]
        for columna in fila
        if columna not in _RECEPCION_CORREGIBLE_CONFIRMADA
    )


def _fila_recepcion(
    recepcion: RecepcionEquipo, checkin_ingreso: bool | None
) -> dict[str, Any]:
    """Las columnas de ``rma.recepcion``, con los usuarios por codigo."""
    confirmacion = recepcion.confirmacion
    no_recibido = recepcion.no_recibido
    datos = recepcion.datos
    return {
        "registro": recepcion.registro.value,
        "estado_fisico": datos.estado_fisico,
        "accesorios": list(datos.accesorios),
        "observaciones": datos.observaciones,
        "notas_internas": datos.notas_internas,
        "observaciones_unificadas": datos.observaciones_unificadas,
        # DEC-AJ-05, DEC-AJ-07 y DEC-AJ-06.
        "trabajo_solicitado": datos.trabajo_solicitado,
        "funcionalidades_verificadas": datos.funcionalidades_verificadas,
        "observaciones_verificacion": datos.observaciones_verificacion,
        "imei_no_disponible": datos.imei_no_disponible,
        "checkin": checkin_ingreso,
        "registrado_por": recepcion.registrado_por,
        "registrado_en": recepcion.registrado_en,
        "confirmada_por": confirmacion.usuario_id if confirmacion else None,
        "confirmada_en": confirmacion.fecha if confirmacion else None,
        "confirmacion_observaciones": (
            confirmacion.observaciones if confirmacion else None
        ),
        "no_recibido_por": no_recibido.usuario_id if no_recibido else None,
        "no_recibido_en": no_recibido.fecha if no_recibido else None,
        "no_recibido_motivo": no_recibido.motivo if no_recibido else None,
    }


def _dominio_json(modelo: BaseModel) -> dict[str, Any]:
    """Como en JSON: los importes salen como texto, sin pasar por float."""
    return modelo.model_dump(mode="json", exclude_computed_fields=True)


def _json(valor: dict[str, Any] | list[Any]) -> str:
    return json.dumps(valor, ensure_ascii=False)


def _definicion(detalle: ReparacionDetail) -> tuple:
    return (
        detalle.tipo_reparacion_id,
        detalle.precio,
        detalle.puntaje,
        detalle.descripcion,
        detalle.nombre_trabajo,
        detalle.modelo_equipo_id,
        detalle.origen_precio,
        detalle.precio_motivo,
        detalle.precio_definido_por,
        detalle.precio_definido_en,
        detalle.solo_precio,
    )


def _escala_o_nada(valor: Decimal | None, que: str) -> Decimal | None:
    """Un importe opcional con dos decimales como maximo."""
    return None if valor is None else _escala(valor, _DOS_DECIMALES, que)


def _escala(valor: Decimal, escala: Decimal, que: str) -> Decimal:
    """El valor tal cual, si la columna lo guarda sin redondear."""
    if valor.quantize(escala) != valor:
        raise PersistenciaError(
            f"El {que} {valor} tiene mas decimales de los que guarda la base."
        )
    return valor
