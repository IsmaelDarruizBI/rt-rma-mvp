"""PDF de los comprobantes con trabajos y precios, desde su snapshot.

    COMPROBANTE_INGRESO       ingreso y autorizacion inicial (MVP v2):
                              recepcion del equipo + trabajos autorizados
    COMPROBANTE_AUTORIZACION  trabajos autorizados por el cliente

Se genera cada vez que se descarga, a partir del documento emitido (que
nunca cambia): no se guarda ningun binario y la misma version da siempre
el mismo PDF. Solo usa lo que el snapshot copio al emitirse; un cambio
posterior de la Orden o de los catalogos no lo altera.

    pdf_de_documento   (nombre de archivo, bytes) de un documento emitido
"""

from datetime import datetime, tzinfo
from decimal import Decimal

from app.core.marca import (
    ACENTO,
    FONDO_SUAVE,
    GRIS_SUAVE,
    NEGRO,
    logo_oficial,
)
from app.core.pdf import ALTO_A4, ANCHO_A4, Pdf, ancho_texto, cortar
from app.domain.models import (
    FORMATO_ORDEN_RECEPCION,
    PLANTILLA_INSTITUCIONAL,
    AjusteEnDocumento,
    CanalComunicacion,
    ClaseAjuste,
    ContenidoComprobanteAutorizacion,
    ContenidoComprobanteIngreso,
    ContenidoComprobanteRecepcion,
    DescuentoEnDocumento,
    DocumentoEmitido,
    GarantiaOrdenEnDocumento,
)
from app.services import PrecondicionInvalidaError
from app.services.garantias import TEXTO_RESULTADO_CHECKIN

MARGEN = 48
DERECHA = ANCHO_A4 - MARGEN
ANCHO_UTIL = DERECHA - MARGEN
PIE = 56

NOMBRE_CANAL = {
    CanalComunicacion.PRESENCIAL: "Presencial",
    CanalComunicacion.TELEFONO: "Teléfono",
    CanalComunicacion.WHATSAPP: "WhatsApp",
    CanalComunicacion.EMAIL: "Email",
    CanalComunicacion.OTRO: "Otro",
}

# Columnas de la tabla de trabajos.
COL_TRABAJO = MARGEN + 6
ANCHO_TRABAJO = 250
COL_AUTORIZACION = COL_TRABAJO + ANCHO_TRABAJO + 12
ANCHO_AUTORIZACION = 150
COL_PRECIO = DERECHA - 6
# P-50 (REQ007.6): un precio indefinido nunca se presenta como $0.
PRECIO_PENDIENTE = "Precio pendiente de definición"
TOTAL_PENDIENTE = "Pendiente de definición"

TITULO_DOCUMENTO = {
    ContenidoComprobanteAutorizacion: "COMPROBANTE DE AUTORIZACIÓN",
    ContenidoComprobanteIngreso: "COMPROBANTE DE INGRESO",
}
TITULO_ORDEN_RECEPCION = "ORDEN DE RECEPCIÓN"


def es_orden_de_recepcion(contenido) -> bool:
    """DEC-AJ-84: emitido como Orden de Recepcion (recepcion o ingreso)."""
    return getattr(contenido, "formato", None) == FORMATO_ORDEN_RECEPCION


def titulo_de(contenido) -> str:
    if es_orden_de_recepcion(contenido):
        return TITULO_ORDEN_RECEPCION
    return TITULO_DOCUMENTO[type(contenido)]


def tiene_pdf(contenido) -> bool:
    """El ingreso y la autorizacion; la recepcion, como Orden de
    Recepcion (DEC-AJ-84)."""
    return isinstance(contenido, tuple(TITULO_DOCUMENTO)) or (
        isinstance(contenido, ContenidoComprobanteRecepcion)
        and es_orden_de_recepcion(contenido)
    )


def importe(valor: Decimal) -> str:
    """$ 85.000,00 (separadores de Argentina)."""
    texto = f"{valor:,.2f}".replace(",", "_").replace(".", ",")
    return "$ " + texto.replace("_", ".")


# DEC-AJ-10 (D-10.5): la cortesia se imprime como cortesia.
NOMBRE_CLASE = {
    ClaseAjuste.DESCUENTO: "Descuento",
    ClaseAjuste.CORTESIA: "Cortesía",
}


def texto_ajuste(ajuste: AjusteEnDocumento) -> str:
    """«Cortesía 10 %» o «Descuento $ 5000.00»."""
    return f"{NOMBRE_CLASE[ajuste.clase]} {ajuste.descripcion}"


def fecha_hora(fecha: datetime, zona: tzinfo) -> str:
    return fecha.astimezone(zona).strftime("%d/%m/%Y %H:%M")


class _Hoja:
    """El PDF con un cursor vertical que salta de pagina solo."""

    def __init__(self, pdf: Pdf, encabezado_tabla=None):
        self.pdf = pdf
        self.y = ALTO_A4 - MARGEN
        self.encabezado_tabla = encabezado_tabla

    def asegurar(self, alto: float) -> None:
        if self.y - alto >= PIE:
            return
        self.pdf.pagina()
        self.y = ALTO_A4 - MARGEN
        if self.encabezado_tabla is not None:
            self.encabezado_tabla(self)

    def bajar(self, alto: float) -> None:
        self.y -= alto

    def parrafo(
        self,
        texto: str,
        *,
        tamano: float = 9.5,
        negrita: bool = False,
        gris: float = 0,
        x: float = MARGEN,
        ancho: float = ANCHO_UTIL,
        interlinea: float = 1.35,
    ) -> None:
        for linea in cortar(texto, ancho, tamano, negrita):
            self.asegurar(tamano * interlinea)
            self.bajar(tamano * interlinea)
            self.pdf.texto(
                x, self.y, linea, tamano=tamano, negrita=negrita, gris=gris
            )

    def titulo(self, texto: str) -> None:
        self.asegurar(34)
        self.bajar(22)
        self.pdf.texto(
            MARGEN, self.y, texto.upper(), tamano=8.5, negrita=True, gris=0.35
        )
        self.bajar(5)
        self.pdf.linea(MARGEN, self.y, DERECHA, self.y)


def _encabezado(hoja: _Hoja, documento: DocumentoEmitido, zona: tzinfo):
    contenido = documento.contenido
    empresa = contenido.empresa
    pdf = hoja.pdf
    arriba = hoja.y
    pdf.texto(MARGEN, arriba - 16, empresa.nombre, tamano=16, negrita=True)
    datos = [
        dato
        for dato in (
            empresa.razon_social,
            f"CUIT {empresa.cuit}" if empresa.cuit else None,
            empresa.direccion,
            " · ".join(d for d in (empresa.telefono, empresa.email) if d),
            # DEC-AJ-09: ausente en los snapshots anteriores.
            f"Horario: {empresa.horario}" if empresa.horario else None,
        )
        if dato
    ]
    y = arriba - 30
    for dato in datos:
        pdf.texto(MARGEN, y, dato, tamano=8.5, gris=0.35)
        y -= 11
    pdf.texto(
        DERECHA,
        arriba - 14,
        titulo_de(contenido),
        tamano=12,
        negrita=True,
        derecha=True,
    )
    pdf.texto(
        DERECHA,
        arriba - 29,
        f"Orden {contenido.orden_id}",
        tamano=10.5,
        negrita=True,
        derecha=True,
    )
    pdf.texto(
        DERECHA,
        arriba - 42,
        f"{documento.id} · versión {documento.version}",
        tamano=8.5,
        gris=0.35,
        derecha=True,
    )
    pdf.texto(
        DERECHA,
        arriba - 53,
        f"Emitido el {fecha_hora(documento.fecha_emision, zona)}",
        tamano=8.5,
        gris=0.35,
        derecha=True,
    )
    hoja.y = min(y + 11, arriba - 53) - 12
    pdf.linea(MARGEN, hoja.y, DERECHA, hoja.y, grosor=1, gris=0.2)


def _cliente_y_equipo(hoja: _Hoja, contenido, zona: tzinfo) -> None:
    hoja.titulo("Cliente y equipo")
    pdf = hoja.pdf
    medio = MARGEN + ANCHO_UTIL / 2 + 6
    cliente = contenido.cliente
    equipo = contenido.equipo
    izquierda = [
        ("Cliente", cliente.nombre_apellido if cliente else "—"),
        # UX-06: el DNI de la copia del documento; si no se cargo, se dice
        # (nunca se inventa).
        ("DNI", (cliente.dni or "sin DNI") if cliente else "—"),
        ("Teléfono", cliente.telefono if cliente else "—"),
    ]
    if cliente and cliente.email:
        izquierda.append(("Email", cliente.email))
    # VAL-01 (DEC-AJ-15): el identificador principal es el IMEI real o, sin
    # el, el provisional generado (que se aclara que no es un IMEI). El
    # interno (``EQP-...``) solo en documentos anteriores, sin ninguno de
    # los dos (UX-02, DEC-AJ-06).
    derecha = [("Equipo", equipo.nombre)]
    provisional = getattr(equipo, "identificador_provisional", None)
    if not equipo.imei and provisional:
        derecha.append(("Identificador provisorio", provisional))
        derecha.append(("IMEI", "no disponible (el provisorio no es un IMEI)"))
    elif not equipo.imei:
        derecha.append(("Identificador", equipo.id))
        if getattr(contenido, "imei_no_disponible", False):
            derecha.append(
                ("IMEI", "no disponible (identificador provisorio)")
            )
    if equipo.capacidad:
        derecha.append(("Capacidad", equipo.capacidad))
    if equipo.color:
        derecha.append(("Color", equipo.color))
    derecha.append(("Ingreso", fecha_hora(contenido.fecha_ingreso, zona)))
    if equipo.imei:
        derecha.append(("IMEI", equipo.imei))
    if equipo.numero_serie:
        derecha.append(("N.º de serie", equipo.numero_serie))
    hoja.asegurar(13 * max(len(izquierda), len(derecha)) + 8)
    y = hoja.y - 4
    for columna, filas in ((MARGEN, izquierda), (medio, derecha)):
        for fila, (etiqueta, valor) in enumerate(filas, start=1):
            pdf.texto(
                columna, y - 13 * fila, f"{etiqueta}:", tamano=9, gris=0.35
            )
            pdf.texto(
                columna + ancho_texto(f"{etiqueta}: ", 9),
                y - 13 * fila,
                valor,
                tamano=9.5,
            )
    hoja.y = y - 13 * max(len(izquierda), len(derecha)) - 4
    if observaciones_unificadas(contenido):
        # DEC-UX-03: un solo texto para lo declarado y lo observado.
        texto = (
            getattr(contenido, "observaciones", None) or equipo.falla_reportada
        )
        hoja.parrafo(f"Observaciones del equipo: {texto}", tamano=9)
    else:
        hoja.parrafo(f"Falla declarada: {equipo.falla_reportada}", tamano=9)


# --- VAL-40 (DEC-AJ-50): cabecera institucional ----------------------------
#
# Para los documentos emitidos con PLANTILLA_INSTITUCIONAL. Los anteriores
# siguen con ``_encabezado`` y ``_cliente_y_equipo`` (mismos bytes).

ANCHO_CAJA = 200
ALTO_LOGO = 38


def _lineas(
    texto: str, ancho: float, tamano: float, negrita=False
) -> list[str]:
    return cortar(texto, ancho, tamano, negrita) or [""]


def _cabecera_institucional(
    hoja: _Hoja, documento: DocumentoEmitido, zona: tzinfo
) -> None:
    """Logo y datos de contacto a la izquierda; tipo de comprobante, Orden,
    numero, emision e identificacion fiscal a la derecha; una franja y un
    borde en el color de acento. Solo en la primera pagina."""
    contenido = documento.contenido
    empresa = contenido.empresa
    pdf = hoja.pdf
    arriba = ALTO_A4 - 34
    pdf.rectangulo(MARGEN, arriba, ANCHO_UTIL, 3, relleno=ACENTO, borde=None)
    tope = arriba - 14

    # Derecha: el comprobante.
    caja_x = DERECHA - ANCHO_CAJA
    texto_x = caja_x + 14
    ancho_texto_caja = ANCHO_CAJA - 24
    titulo = _lineas(
        titulo_de(contenido), ancho_texto_caja, 9, negrita=True
    )
    filas: list[tuple[str, float, bool, float]] = [
        (linea, 9, True, 11) for linea in titulo
    ]
    filas.append((f"Orden {contenido.orden_id}", 15, True, 19))
    filas.append(
        (f"N.º {documento.id} · versión {documento.version}", 8, False, 11)
    )
    filas.append(
        (f"Emisión: {fecha_hora(documento.fecha_emision, zona)}", 8, False, 11)
    )
    fiscales = [
        dato
        for dato in (
            empresa.razon_social,
            f"CUIT {empresa.cuit}" if empresa.cuit else None,
        )
        if dato
    ]
    for dato in fiscales:
        for linea in _lineas(dato, ancho_texto_caja, 8):
            filas.append((linea, 8, False, 11))
    alto_caja = 12 + sum(alto for *_, alto in filas) + 8
    pdf.rectangulo(
        caja_x,
        tope - alto_caja,
        ANCHO_CAJA,
        alto_caja,
        relleno=FONDO_SUAVE,
        borde=None,
    )
    pdf.rectangulo(
        caja_x, tope - alto_caja, 3, alto_caja, relleno=ACENTO, borde=None
    )
    y = tope - 12
    for indice, (linea, tamano, negrita, alto) in enumerate(filas):
        y -= alto - (2 if indice == 0 else 0)
        pdf.texto(
            texto_x,
            y + (alto - tamano) / 2,
            linea,
            tamano=tamano,
            negrita=negrita,
            color=NEGRO if negrita else None,
            gris=GRIS_SUAVE,
        )
    abajo_caja = tope - alto_caja

    # Izquierda: la empresa.
    ancho_izquierda = caja_x - MARGEN - 18
    logo = logo_oficial()
    if logo is not None:
        ancho_logo = min(ALTO_LOGO * logo.proporcion, ancho_izquierda)
        alto_logo = ancho_logo / logo.proporcion
        pdf.imagen(logo, MARGEN, tope - alto_logo, ancho_logo, alto_logo)
        y = tope - alto_logo - 6
    else:
        # Logotipo tipografico provisional: el nombre completo, achicado
        # hasta 13 pt y, si igual no entra, en varias lineas (nunca cortado).
        nombre = empresa.nombre.upper()
        tamano = 19.0
        while (
            tamano > 13 and ancho_texto(nombre, tamano, True) > ancho_izquierda
        ):
            tamano -= 0.5
        y = tope
        for linea in _lineas(nombre, ancho_izquierda, tamano, negrita=True):
            y -= tamano + 1
            pdf.texto(
                MARGEN, y, linea, tamano=tamano, negrita=True, color=NEGRO
            )
        pdf.texto(
            MARGEN,
            y - 12,
            "SERVICIO TÉCNICO",
            tamano=7.5,
            negrita=True,
            color=ACENTO,
        )
        y -= 18
    contacto = [
        dato
        for dato in (
            empresa.direccion,
            " · ".join(
                d
                for d in (
                    f"Tel. {empresa.telefono}" if empresa.telefono else None,
                    empresa.email,
                )
                if d
            ),
            f"Horario: {empresa.horario}" if empresa.horario else None,
        )
        if dato
    ]
    for dato in contacto:
        for linea in _lineas(dato, ancho_izquierda, 8.2):
            y -= 11
            pdf.texto(MARGEN, y, linea, tamano=8.2, gris=GRIS_SUAVE)
    hoja.y = min(y - 4, abajo_caja) - 10
    pdf.linea(MARGEN, hoja.y, DERECHA, hoja.y, grosor=0.6, gris=0.78)


def _panel_cliente_y_equipo(hoja: _Hoja, contenido, zona: tzinfo) -> None:
    """Cliente (o sector solicitante) y equipo, en un panel de dos columnas;
    los textos largos se cortan en varias lineas, nunca se superponen.

    Cada dato va como rotulo (gris, chico) y valor (negro) por separado."""
    pdf = hoja.pdf
    cliente = contenido.cliente
    equipo = contenido.equipo
    separacion = 18
    ancho_columna = (ANCHO_UTIL - 24 - separacion) / 2
    columnas_x = (MARGEN + 12, MARGEN + 12 + ancho_columna + separacion)

    if cliente is not None:
        izquierda = [
            ("etiqueta", "CLIENTE"),
            ("destacado", cliente.nombre_apellido),
            # UX-06: si no se cargo el DNI, se dice; no se inventa.
            ("dato", "DNI", cliente.dni)
            if cliente.dni
            else ("normal", "sin DNI"),
        ]
        if cliente.telefono:
            izquierda.append(("dato", "Tel.", cliente.telefono))
        if cliente.email:
            izquierda.append(("dato", "Email", cliente.email))
    else:
        izquierda = [
            ("etiqueta", "SECTOR SOLICITANTE"),
            ("destacado", "Equipos RT"),
        ]
        if contenido.referencia_rt:
            izquierda.append(("dato", "Gestión RT", contenido.referencia_rt))
    derecha = [("etiqueta", "EQUIPO"), ("destacado", equipo.nombre)]
    # VAL-01 (DEC-AJ-15): el IMEI real o, sin el, el identificador
    # provisional (que no es un IMEI); el interno solo en documentos sin
    # ninguno de los dos (UX-02, DEC-AJ-06). Los mismos textos que antes.
    provisional = getattr(equipo, "identificador_provisional", None)
    if equipo.imei:
        derecha.append(("dato", "IMEI", equipo.imei))
    elif provisional:
        derecha.append(("dato", "Identificador provisorio", provisional))
        derecha.append(
            ("dato", "IMEI", "no disponible (el provisorio no es un IMEI)")
        )
    else:
        derecha.append(("dato", "Identificador", equipo.id))
        if getattr(contenido, "imei_no_disponible", False):
            derecha.append(
                ("dato", "IMEI", "no disponible (identificador provisorio)")
            )
    if equipo.capacidad:
        derecha.append(("dato", "Capacidad", equipo.capacidad))
    if equipo.color:
        derecha.append(("dato", "Color", equipo.color))
    if equipo.numero_serie:
        derecha.append(("dato", "N.º de serie", equipo.numero_serie))
    derecha.append(
        ("dato", "Ingreso", fecha_hora(contenido.fecha_ingreso, zona))
    )

    # Cada linea: (alto, [(desplazamiento, texto, tamano, negrita, color)]).
    def armar(filas):
        lineas = []
        for fila in filas:
            estilo, texto = fila[0], fila[1]
            if estilo == "etiqueta":
                lineas.append((11, [(0, texto, 7, True, ACENTO)]))
            elif estilo == "destacado":
                for linea in _lineas(texto, ancho_columna, 10, negrita=True):
                    lineas.append((13, [(0, linea, 10, True, NEGRO)]))
            elif estilo == "dato":
                rotulo, valor = texto, fila[2]
                sangria = ancho_texto(rotulo, 7.5, True) + 5
                partes = _lineas(valor, ancho_columna - sangria, 8.8)
                lineas.append(
                    (
                        11.5,
                        [
                            (0, rotulo, 7.5, True, None),
                            (sangria, partes[0], 8.8, False, NEGRO),
                        ],
                    )
                )
                for parte in partes[1:]:
                    lineas.append(
                        (11.5, [(sangria, parte, 8.8, False, NEGRO)])
                    )
            else:
                for linea in _lineas(texto, ancho_columna, 8.8):
                    lineas.append((11.5, [(0, linea, 8.8, False, None)]))
        return lineas

    bloques = [armar(izquierda), armar(derecha)]
    alto = 10 + max(sum(salto for salto, _ in b) for b in bloques) + 8
    hoja.asegurar(alto + 10)
    hoja.bajar(10)
    pdf.rectangulo(
        MARGEN,
        hoja.y - alto,
        ANCHO_UTIL,
        alto,
        relleno=FONDO_SUAVE,
        borde=None,
    )
    for x, lineas in zip(columnas_x, bloques, strict=True):
        y = hoja.y - 10
        for salto, partes in lineas:
            y -= salto
            for desplazamiento, texto, tamano, negrita, color in partes:
                pdf.texto(
                    x + desplazamiento,
                    y + (salto - tamano) / 2,
                    texto,
                    tamano=tamano,
                    negrita=negrita,
                    color=color,
                    gris=GRIS_SUAVE if color is None else 0,
                )
    hoja.bajar(alto)
    # Lo declarado y observado (VAL-39: puede no haber observacion).
    if observaciones_unificadas(contenido):
        texto = (
            getattr(contenido, "observaciones", None) or equipo.falla_reportada
        )
        etiqueta = "Observaciones del equipo"
    else:
        texto = equipo.falla_reportada
        etiqueta = "Falla declarada"
    hoja.bajar(4)
    hoja.parrafo(
        f"{etiqueta}: {texto.strip() or 'sin observaciones'}", tamano=9
    )


def observaciones_unificadas(contenido) -> bool:
    """DEC-UX-03: el ingreso se registro con el texto unico «Observaciones
    del equipo» (marca explicita de la recepcion): se muestra una vez. En
    lo registrado antes, cada dato con su nombre."""
    return bool(getattr(contenido, "observaciones_unificadas", False))


def _dato(hoja: _Hoja, etiqueta: str, valor: str) -> None:
    """Una linea "Etiqueta: valor" que corta el valor si es largo."""
    sangria = ancho_texto(f"{etiqueta}: ", 9)
    lineas = cortar(valor, ANCHO_UTIL - sangria, 9.5)
    for indice, linea in enumerate(lineas):
        hoja.asegurar(13)
        hoja.bajar(13)
        if indice == 0:
            hoja.pdf.texto(MARGEN, hoja.y, f"{etiqueta}:", tamano=9, gris=0.35)
        hoja.pdf.texto(MARGEN + sangria, hoja.y, linea, tamano=9.5)


def _recepcion(
    hoja: _Hoja,
    contenido: ContenidoComprobanteIngreso | ContenidoComprobanteRecepcion,
    zona: tzinfo,
    pin: str | None = None,
) -> None:
    """Como se recibio el equipo. Solo lo visible: nunca notas internas.

    REQ027 (DEC-AJ-103): ``pin``, el PIN de desbloqueo vigente, solo al
    imprimir y solo si existe y el usuario puede verlo. No viene del
    documento emitido (que nunca lo guarda): lo pasa quien arma el PDF."""
    hoja.titulo("Recepción del equipo")
    hoja.bajar(2)
    if pin:
        _dato(hoja, "PIN de desbloqueo", pin)
    # DEC-AJ-05: lo que pidio el cliente, en texto libre.
    if contenido.trabajo_solicitado:
        _dato(hoja, "Trabajo solicitado", contenido.trabajo_solicitado)
    unificadas = observaciones_unificadas(contenido)
    # DEC-UX-03: con el texto unico no hay un estado fisico aparte (ya salio
    # una vez como «Observaciones del equipo»).
    if not unificadas or contenido.estado_fisico:
        _dato(hoja, "Estado físico", contenido.estado_fisico or "—")
    # Ya no se piden al ingresar: solo si la Orden los tiene registrados.
    if contenido.accesorios:
        _dato(hoja, "Accesorios", ", ".join(contenido.accesorios))
    # DEC-AJ-07: informativa; no es el check-in de entrega.
    if contenido.funcionalidades_verificadas is not None:
        respuesta = "Sí" if contenido.funcionalidades_verificadas else "No"
        if contenido.observaciones_verificacion:
            respuesta += f". {contenido.observaciones_verificacion}"
        _dato(hoja, "Funcionalidades verificadas al ingresar", respuesta)
    # DEC-AJ-94 (D-G16): el resultado nuevo con su texto; un documento
    # anterior, como siempre.
    resultado = getattr(contenido, "resultado_checkin", None)
    if resultado is not None:
        _dato(hoja, "Check-in", TEXTO_RESULTADO_CHECKIN[resultado])
    elif contenido.checkin is not None:
        _dato(
            hoja,
            "Check-in",
            "Realizado" if contenido.checkin else "No realizado",
        )
    garantia_orden = getattr(contenido, "garantia_orden", None)
    if garantia_orden is not None:
        _dato(
            hoja,
            "Garantía de la Orden",
            texto_garantia_orden(garantia_orden),
        )
        if garantia_orden.vence_referencia is not None:
            _dato(
                hoja,
                "Garantía RMA",
                "Vencimiento de la garantía original: "
                f"{garantia_orden.vence_referencia.strftime('%d/%m/%Y')}",
            )
    if contenido.observaciones and not unificadas:
        _dato(hoja, "Observaciones", contenido.observaciones)
    for nota in contenido.notas:
        _dato(hoja, "Observación", nota)
    if contenido.confirmada_en is not None:
        recibio = (
            f" por {contenido.confirmada_por.nombre}"
            if contenido.confirmada_por
            else ""
        )
        _dato(
            hoja,
            "Recibido",
            f"{fecha_hora(contenido.confirmada_en, zona)}{recibio}",
        )


def _encabezado_tabla(hoja: _Hoja, medio: str = "Autorización del cliente"):
    pdf = hoja.pdf
    hoja.bajar(18)
    pdf.rectangulo(
        MARGEN, hoja.y - 5, ANCHO_UTIL, 18, relleno=0.93, borde=None
    )
    pdf.texto(COL_TRABAJO, hoja.y, "Trabajo", tamano=8.5, negrita=True)
    pdf.texto(COL_AUTORIZACION, hoja.y, medio, tamano=8.5, negrita=True)
    pdf.texto(
        COL_PRECIO, hoja.y, "Precio", tamano=8.5, negrita=True, derecha=True
    )
    hoja.bajar(6)


def _totales(
    hoja: _Hoja,
    subtotal: Decimal | None,
    descuento: DescuentoEnDocumento | None,
    total: Decimal,
    contenido=None,
) -> None:
    """Total autorizado; con descuento, antes el subtotal y el descuento.

    DEC-AJ-10: en los emitidos desde entonces, los ajustes de los trabajos
    (ya en cada renglon) y el de la Orden van en lineas aparte, con su
    clase y sin el motivo (queda en el registro interno).
    """
    pdf = hoja.pdf
    filas: list[tuple[str, str, bool]] = []
    por_trabajo = bool(getattr(contenido, "ajustes_por_trabajo", False))
    if por_trabajo and descuento is not None and subtotal is not None:
        filas.append(("Subtotal", importe(subtotal), False))
        de_trabajos = sum(
            (t.ajuste.importe for t in contenido.trabajos if t.ajuste),
            Decimal("0"),
        )
        if de_trabajos > 0:
            filas.append(
                (
                    "Ajustes de los trabajos",
                    "- " + importe(de_trabajos),
                    False,
                )
            )
        if contenido.ajuste_orden is not None:
            filas.append(
                (
                    f"{texto_ajuste(contenido.ajuste_orden)} sobre la Orden",
                    "- " + importe(contenido.ajuste_orden.importe),
                    False,
                )
            )
        descuento = None
    elif descuento is not None and subtotal is not None:
        filas.append(("Subtotal", importe(subtotal), False))
        filas.append(
            (
                f"Descuento ({descuento.descripcion})",
                "- " + importe(descuento.importe),
                False,
            )
        )
    orden_recepcion = es_orden_de_recepcion(contenido)
    # P-50 (REQ007.6): con precios pendientes, el total suma solo los
    # definidos (parcial); sin ninguno definido no hay total.
    pendientes = bool(
        orden_recepcion and getattr(contenido, "trabajos_precio_pendiente", [])
    )
    sin_total = pendientes and not contenido.trabajos
    if sin_total:
        filas.append(("Total estimado", TOTAL_PENDIENTE, True))
    elif pendientes:
        filas.append(("Total estimado parcial", importe(total), True))
    else:
        rotulo_total = "Total" if orden_recepcion else "Total autorizado"
        filas.append((rotulo_total, importe(total), True))
    # DEC-AJ-84: lo cobrado como sena y lo que queda por pagar.
    if orden_recepcion and getattr(contenido, "pagado", None):
        filas.append(("Seña", "- " + importe(contenido.pagado), False))
    if orden_recepcion and getattr(contenido, "saldo", None) is not None:
        if sin_total:
            filas.append(("Saldo", TOTAL_PENDIENTE, True))
        elif pendientes:
            filas.append(("Saldo parcial", importe(contenido.saldo), True))
        else:
            filas.append(("Saldo", importe(contenido.saldo), True))
    hoja.asegurar(8 + 16 * len(filas) + (13 if descuento else 0))
    for etiqueta, valor, negrita in filas:
        hoja.bajar(18 if negrita else 15)
        tamano = 10.5 if negrita else 9.5
        pdf.texto(
            COL_AUTORIZACION, hoja.y, etiqueta, tamano=tamano, negrita=negrita
        )
        pdf.texto(
            COL_PRECIO,
            hoja.y,
            valor,
            tamano=tamano,
            negrita=negrita,
            derecha=True,
        )
    if descuento is not None:
        hoja.parrafo(
            f"Motivo del descuento: {descuento.motivo}",
            tamano=8.5,
            gris=0.3,
            x=COL_AUTORIZACION,
            ancho=DERECHA - COL_AUTORIZACION,
        )


def _como_se_autorizo(trabajo) -> str:
    """El canal de la decision o, VAL-15, «Agregado por Recepcion». DEC-AJ-98:
    «Automática, con precio» si se autorizo al definirse con precio (los
    documentos anteriores no tienen la marca y se imprimen igual)."""
    canal = getattr(trabajo, "canal", None)
    if canal is None:
        if getattr(trabajo, "autorizacion_automatica", False):
            return "Automática, con precio"
        return "Agregado por Recepción"
    return NOMBRE_CANAL.get(canal, canal.value)


def texto_garantia_orden(garantia: GarantiaOrdenEnDocumento) -> str:
    """REQ015 (DEC-AJ-93): la garantia unica de la Orden en una linea."""
    if garantia.pendiente or garantia.dias is None:
        if garantia.vence_referencia is not None:
            # D-G14: Garantia RMA, sin check-in.
            return (
                "Hasta el vencimiento de la garantía original ("
                f"{garantia.vence_referencia.strftime('%d/%m/%Y')})"
            )
        if garantia.rma:
            # Una Garantia RMA no tiene check-in.
            return "Sin garantía de referencia"
        return "Garantía a definir según check-in"
    if garantia.dias == 0:
        if garantia.vence is not None:
            # D-G14: Garantia RMA entregada el ultimo dia de la original.
            return (
                f"Hasta el {garantia.vence.strftime('%d/%m/%Y')} "
                "(vencimiento de la garantía original)"
            )
        return "Sin garantía"
    dias = f"{garantia.dias} día{'s' if garantia.dias != 1 else ''}"
    if garantia.vence is not None:
        return f"{dias} (vence {garantia.vence.strftime('%d/%m/%Y')})"
    return f"{dias} desde la entrega · trabajos y repuestos de esta Orden"


def _garantia(trabajo) -> str:
    dias = getattr(trabajo, "garantia_dias", None)
    if dias is None:
        return "—"
    if dias == 0:
        return "Sin garantía"
    return f"{dias} día{'s' if dias != 1 else ''}"


def _encabezado_reparaciones(hoja: _Hoja) -> None:
    _encabezado_tabla(hoja, "Garantía")


def _trabajos(hoja: _Hoja, contenido, zona: tzinfo) -> None:
    # DEC-AJ-84: en la Orden de Recepcion, las reparaciones con su garantia
    # (la autorizacion es la firma del cliente en esta misma hoja).
    orden_recepcion = es_orden_de_recepcion(contenido)
    encabezado = (
        _encabezado_reparaciones if orden_recepcion else _encabezado_tabla
    )
    hoja.titulo(
        "Reparaciones"
        if orden_recepcion
        else "Trabajos autorizados por el cliente"
    )
    encabezado(hoja)
    hoja.encabezado_tabla = encabezado
    pdf = hoja.pdf
    for numero, trabajo in enumerate(contenido.trabajos, start=1):
        nombre = cortar(f"{numero}. {trabajo.nombre}", ANCHO_TRABAJO, 9.5)
        autorizacion = cortar(
            # DEC-AJ-93: la garantia es de la Orden (figura arriba).
            "La de la Orden"
            if orden_recepcion
            and getattr(contenido, "garantia_orden", None) is not None
            else _garantia(trabajo)
            if orden_recepcion
            else f"{fecha_hora(trabajo.autorizado_en, zona)} · "
            f"{_como_se_autorizo(trabajo)}",
            ANCHO_AUTORIZACION,
            9,
        )
        # DEC-AJ-10 (D-10.5): precio original, ajuste y precio final.
        ajuste = getattr(trabajo, "ajuste", None)
        renglon_ajuste = (
            cortar(
                f"{texto_ajuste(ajuste)}: - {importe(ajuste.importe)} · "
                f"Precio final {importe(trabajo.precio_final)}",
                ANCHO_TRABAJO,
                8.5,
            )
            if ajuste is not None and trabajo.precio_final is not None
            else []
        )
        alto = (
            13 * max(len(nombre), len(autorizacion))
            + 12 * len(renglon_ajuste)
            + 6
        )
        hoja.asegurar(alto)
        y = hoja.y
        for indice, linea in enumerate(nombre):
            pdf.texto(COL_TRABAJO, y - 13 * (indice + 1), linea, tamano=9.5)
        for indice, linea in enumerate(autorizacion):
            pdf.texto(
                COL_AUTORIZACION,
                y - 13 * (indice + 1),
                linea,
                tamano=9,
                gris=0.25,
            )
        pdf.texto(
            COL_PRECIO,
            y - 13,
            importe(trabajo.precio),
            tamano=9.5,
            derecha=True,
        )
        base = y - 13 * max(len(nombre), len(autorizacion))
        for indice, linea in enumerate(renglon_ajuste):
            pdf.texto(
                COL_TRABAJO + 10,
                base - 12 * (indice + 1),
                linea,
                tamano=8.5,
                gris=0.3,
            )
        hoja.bajar(alto)
        pdf.linea(MARGEN, hoja.y + 3, DERECHA, hoja.y + 3, gris=0.85)
    pendientes = (
        getattr(contenido, "trabajos_precio_pendiente", [])
        if orden_recepcion
        else []
    )
    _trabajos_precio_pendiente(
        hoja, contenido, pendientes, desde=len(contenido.trabajos) + 1
    )
    hoja.encabezado_tabla = None
    if pendientes and contenido.trabajos:
        hoja.bajar(4)
        hoja.parrafo(
            "Hay precios pendientes de definición: el total estimado suma "
            "solo los precios definidos.",
            tamano=8.5,
            gris=0.3,
        )
    if isinstance(contenido, ContenidoComprobanteIngreso):
        _totales(
            hoja,
            contenido.subtotal,
            contenido.descuento,
            contenido.total,
            contenido,
        )
    else:
        _totales(
            hoja,
            contenido.subtotal_autorizado,
            contenido.descuento,
            contenido.total_autorizado,
            contenido,
        )


def _trabajos_precio_pendiente(
    hoja: _Hoja, contenido, pendientes, *, desde: int
) -> None:
    """P-50 (REQ007.6): las reparaciones de la Orden de Recepcion con el
    precio pendiente: el nombre, «Precio pendiente de definicion» debajo
    (nunca $0) y la garantia como las demas."""
    pdf = hoja.pdf
    for numero, trabajo in enumerate(pendientes, start=desde):
        nombre = cortar(f"{numero}. {trabajo.nombre}", ANCHO_TRABAJO, 9.5)
        garantia = cortar(
            "La de la Orden"
            if getattr(contenido, "garantia_orden", None) is not None
            else _garantia(trabajo),
            ANCHO_AUTORIZACION,
            9,
        )
        alto = 13 * max(len(nombre), len(garantia)) + 12 + 6
        hoja.asegurar(alto)
        y = hoja.y
        for indice, linea in enumerate(nombre):
            pdf.texto(COL_TRABAJO, y - 13 * (indice + 1), linea, tamano=9.5)
        for indice, linea in enumerate(garantia):
            pdf.texto(
                COL_AUTORIZACION,
                y - 13 * (indice + 1),
                linea,
                tamano=9,
                gris=0.25,
            )
        pdf.texto(COL_PRECIO, y - 13, "—", tamano=9.5, derecha=True)
        base = y - 13 * max(len(nombre), len(garantia))
        pdf.texto(
            COL_TRABAJO + 10,
            base - 12,
            PRECIO_PENDIENTE,
            tamano=8.5,
            gris=0.3,
        )
        hoja.bajar(alto)
        pdf.linea(MARGEN, hoja.y + 3, DERECHA, hoja.y + 3, gris=0.85)


def _version(hoja: _Hoja, documento: DocumentoEmitido) -> None:
    if documento.version == 1 or not documento.reemplaza_a:
        return
    hoja.bajar(10)
    texto = (
        f"Esta versión reemplaza a {documento.reemplaza_a}, que se conserva "
        "sin cambios."
    )
    if documento.motivo:
        texto += f" {documento.motivo}"
    hoja.parrafo(texto, tamano=8.5, gris=0.3)


def _leyenda(hoja: _Hoja, contenido) -> None:
    pdf = hoja.pdf
    lineas = cortar(contenido.leyenda, ANCHO_UTIL - 20, 9)
    alto = 16 + 13 + 12.5 * len(lineas) + 6
    hoja.asegurar(alto + 16)
    hoja.bajar(16)
    pdf.rectangulo(
        MARGEN, hoja.y - alto, ANCHO_UTIL, alto, relleno=0.96, borde=0.75
    )
    y = hoja.y - 18
    pdf.texto(
        MARGEN + 10,
        y,
        "No es un comprobante de pago.",
        tamano=10,
        negrita=True,
    )
    for linea in lineas:
        y -= 12.5
        pdf.texto(MARGEN + 10, y, linea, tamano=9, gris=0.2)
    hoja.bajar(alto)


def _pie_de_empresa(hoja: _Hoja, contenido) -> None:
    """DEC-AJ-09: el pie libre que Administracion configuro, tal como se
    copio al emitir (ausente en los snapshots anteriores)."""
    pie = contenido.empresa.pie_comprobante
    if not pie:
        return
    hoja.bajar(10)
    for parrafo in pie.splitlines():
        if parrafo.strip():
            hoja.parrafo(parrafo.strip(), tamano=8.5, gris=0.3)


def _firma(hoja: _Hoja) -> None:
    """UX-06 y UX-07: espacio para la firma y la aclaracion del cliente. La
    firma es opcional (DEC-MI-06): el papel firmado o su foto se registran
    despues en la Orden y nunca bloquean la recepcion."""
    pdf = hoja.pdf
    alto = 78
    hoja.asegurar(alto + 16)
    hoja.bajar(16)
    pdf.rectangulo(
        MARGEN, hoja.y - alto, ANCHO_UTIL, alto, relleno=None, borde=0.6
    )
    pdf.texto(
        MARGEN + 10,
        hoja.y - 16,
        "Conformidad del cliente con la recepción del equipo",
        tamano=9.5,
        negrita=True,
    )
    base = hoja.y - alto + 22
    ancho = (ANCHO_UTIL - 40) / 3
    for indice, etiqueta in enumerate(("Firma", "Aclaración", "DNI")):
        x = MARGEN + 10 + indice * (ancho + 10)
        pdf.linea(x, base, x + ancho, base, gris=0.4)
        pdf.texto(x, base - 12, etiqueta, tamano=8.5, gris=0.35)
    hoja.bajar(alto)


def _firmas_orden_recepcion(hoja: _Hoja) -> None:
    """DEC-AJ-84: la conformidad del cliente (que autoriza las reparaciones
    y sus precios) y la de quien recibe el equipo en el local."""
    pdf = hoja.pdf
    alto = 78
    hoja.asegurar(alto + 16)
    hoja.bajar(16)
    ancho_caja = (ANCHO_UTIL - 12) / 2
    for indice, (titulo, etiquetas) in enumerate(
        (
            ("Conformidad del cliente", ("Firma", "Aclaración", "DNI")),
            ("Recibió por el local", ("Firma", "Aclaración")),
        )
    ):
        x0 = MARGEN + indice * (ancho_caja + 12)
        pdf.rectangulo(
            x0, hoja.y - alto, ancho_caja, alto, relleno=None, borde=0.6
        )
        pdf.texto(x0 + 10, hoja.y - 16, titulo, tamano=9.5, negrita=True)
        base = hoja.y - alto + 22
        ancho = (ancho_caja - 20 - 8 * (len(etiquetas) - 1)) / len(etiquetas)
        for posicion, etiqueta in enumerate(etiquetas):
            x = x0 + 10 + posicion * (ancho + 8)
            pdf.linea(x, base, x + ancho, base, gris=0.4)
            pdf.texto(x, base - 12, etiqueta, tamano=8.5, gris=0.35)
    hoja.bajar(alto)


def _sin_reparaciones(hoja: _Hoja, contenido) -> None:
    """Orden de Recepcion sin reparaciones definidas (diagnostico
    posterior): se dice, y la sena si se cobro."""
    hoja.titulo("Reparaciones")
    hoja.bajar(4)
    hoja.parrafo(
        "Sin reparaciones definidas al ingresar: se informarán con el "
        "diagnóstico técnico.",
        tamano=9,
    )
    if contenido.pagado:
        _dato(hoja, "Seña", importe(contenido.pagado))


def _pies(pdf: Pdf, documento: DocumentoEmitido) -> None:
    contenido = documento.contenido
    total = pdf.cantidad_paginas
    for indice in range(total):
        lienzo = pdf.en_pagina(indice)
        lienzo.linea(MARGEN, PIE - 14, DERECHA, PIE - 14, gris=0.8)
        lienzo.texto(
            MARGEN,
            PIE - 26,
            f"{contenido.empresa.nombre} · Orden {contenido.orden_id} · "
            f"{documento.id}",
            tamano=7.5,
            gris=0.4,
        )
        lienzo.texto(
            DERECHA,
            PIE - 26,
            f"Página {indice + 1} de {total}",
            tamano=7.5,
            gris=0.4,
            derecha=True,
        )


def pdf_comprobante_autorizacion(
    documento: DocumentoEmitido,
    *,
    zona_horaria: tzinfo,
    pin: str | None = None,
) -> bytes:
    """PDF del comprobante de autorizacion o del de ingreso.

    Comparten el armado; el de ingreso suma la recepcion del equipo.
    """
    contenido = documento.contenido
    nombre = titulo_de(contenido).capitalize()
    pdf = Pdf(
        titulo=f"{nombre} {documento.id} — Orden {contenido.orden_id}",
        fecha=documento.fecha_emision,
        autor=contenido.empresa.nombre,
    )
    hoja = _Hoja(pdf)
    if contenido.plantilla == PLANTILLA_INSTITUCIONAL:
        # VAL-40: lo emitido desde la plantilla institucional.
        _cabecera_institucional(hoja, documento, zona_horaria)
        _panel_cliente_y_equipo(hoja, contenido, zona_horaria)
    else:
        # Lo emitido antes: la cabecera de siempre (mismos bytes).
        _encabezado(hoja, documento, zona_horaria)
        _cliente_y_equipo(hoja, contenido, zona_horaria)
    if isinstance(
        contenido, ContenidoComprobanteIngreso | ContenidoComprobanteRecepcion
    ):
        _recepcion(hoja, contenido, zona_horaria, pin)
    if isinstance(contenido, ContenidoComprobanteRecepcion):
        _sin_reparaciones(hoja, contenido)
    else:
        _trabajos(hoja, contenido, zona_horaria)
    _version(hoja, documento)
    _leyenda(hoja, contenido)
    if es_orden_de_recepcion(contenido):
        _firmas_orden_recepcion(hoja)
    elif isinstance(contenido, ContenidoComprobanteIngreso):
        _firma(hoja)
    _pie_de_empresa(hoja, contenido)
    _pies(pdf, documento)
    return pdf.bytes()


def es_comprobante_de_ingreso(contenido) -> bool:
    """REQ027: el comprobante de ingreso del equipo (o la Orden de
    Recepcion que lo reemplaza, DEC-AJ-84), el unico que lleva el PIN al
    imprimirse."""
    return tiene_pdf(contenido) and isinstance(
        contenido, ContenidoComprobanteIngreso | ContenidoComprobanteRecepcion
    )


def pdf_de_documento(
    documento: DocumentoEmitido,
    *,
    zona_horaria: tzinfo,
    pin: str | None = None,
) -> tuple[str, bytes]:
    """Nombre de archivo y PDF de un documento emitido.

    Se descargan como PDF el comprobante de ingreso y el de autorizacion;
    los demas se imprimen (o guardan como PDF) desde el navegador.
    """
    if not tiene_pdf(documento.contenido):
        raise PrecondicionInvalidaError(
            f"{documento.id} no se descarga como PDF: se imprime desde la "
            "pantalla de la Orden."
        )
    return (
        f"{documento.id}.pdf",
        pdf_comprobante_autorizacion(
            documento,
            zona_horaria=zona_horaria,
            pin=(
                pin if es_comprobante_de_ingreso(documento.contenido) else None
            ),
        ),
    )
