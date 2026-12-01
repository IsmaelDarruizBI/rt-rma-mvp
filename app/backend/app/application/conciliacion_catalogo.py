"""Conciliacion de la tabla maestra (inventario declarado) con las compras
historicas, y el Excel para la revision del negocio.

- La tabla maestra es el formato normalizado de la importacion
  (``importacion_productos.COLUMNAS``): un producto por fila, con su SKU y
  nombre originales, la cantidad inicial y la fecha del inventario.
- Las compras son historicas: se cruzan por SKU exacto solo para informar.
  **Nunca se suman al stock.** El saldo de referencia es la cantidad
  inicial del inventario, sujeta a esta conciliacion.
- No se fusiona nada por coincidencias parciales de nombre: los nombres
  parecidos se listan para revisar.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .importacion_productos import PlanImportacion

# Formato normalizado de las compras (el archivo del negocio se adapta a
# estas columnas antes de conciliar; no se reconstruye desde ejemplos).
COLUMNAS_COMPRAS = (
    "sku",
    "descripcion",
    "cantidad",
    "fecha",
    "proveedor",
    "pedido",
)

IMPORTABLES = ("NUEVO", "YA_EXISTE")

# Columnas de la tabla maestra en el Excel (encabezado, clave de la fila).
TABLA_MAESTRA = (
    ("SKU original", "sku_original"),
    ("Nombre original del inventario", "nombre_original"),
    ("Clase", "clase"),
    ("Categoría RMA", "categoria"),
    ("Subcategoría", "subcategoria"),
    ("Nombre normalizado", "nombre"),
    ("Marca fabricante", "marca_fabricante"),
    ("Características", "caracteristicas"),
    ("Marca del equipo", "marca_equipo"),
    ("Modelos compatibles", "modelos"),
    ("Modelos pendientes", "modelos_pendientes"),
    ("Cantidad inicial", "cantidad_inicial"),
    ("Fecha de inventario", "fecha_inventario"),
    ("Estado de validación", "estado_validacion"),
    ("Observación", "observacion"),
    # Solo como referencia: la categoria del inventario original no es la
    # Categoria RMA.
    ("Categoría del inventario original (referencia)", "categoria_origen"),
)


def _texto(valor) -> str:
    return " ".join(str(valor or "").split())


def _numero(valor) -> Decimal | None:
    texto = _texto(valor).replace(",", ".")
    if not texto:
        return None
    try:
        numero = Decimal(texto)
    except InvalidOperation:
        return None
    return numero if numero.is_finite() else None


def _agrupar_compras(compras: Sequence[dict]) -> dict[str, dict]:
    """Las compras por SKU (sin SKU, por descripcion exacta)."""
    grupos: dict[str, dict] = {}
    for indice, compra in enumerate(compras, start=2):
        sku = _texto(compra.get("sku"))
        descripcion = _texto(compra.get("descripcion"))
        clave = (
            f"SKU:{sku.casefold()}"
            if sku
            else f"DESC:{descripcion.casefold()}"
        )
        grupo = grupos.setdefault(
            clave,
            {
                "sku": sku or None,
                "descripciones": [],
                "filas": [],
                "cantidad_total": Decimal(0),
                "cantidades_invalidas": 0,
                "fechas": [],
            },
        )
        grupo["filas"].append(indice)
        if descripcion and descripcion not in grupo["descripciones"]:
            grupo["descripciones"].append(descripcion)
        cantidad = _numero(compra.get("cantidad"))
        if cantidad is None:
            grupo["cantidades_invalidas"] += 1
        else:
            grupo["cantidad_total"] += cantidad
        fecha = _texto(compra.get("fecha"))
        if fecha:
            grupo["fechas"].append(fecha)
    return grupos


def conciliar(
    maestra: Sequence[dict], compras: Sequence[dict], plan: PlanImportacion
) -> dict:
    """Las listas de la conciliacion. ``plan`` es el de la tabla maestra
    (en el mismo orden: la fila N del plan es ``maestra[N - 2]``)."""
    grupos = _agrupar_compras(compras)
    skus_maestra: set[str] = set()
    filas = []
    for f in plan.filas:
        datos = maestra[f.numero - 2]
        sku = _texto(datos.get("sku_original"))
        compra = grupos.get(f"SKU:{sku.casefold()}") if sku else None
        if sku:
            skus_maestra.add(sku.casefold())
        filas.append(
            {
                "fila": f.numero,
                **{
                    clave: _texto(datos.get(clave))
                    for _, clave in TABLA_MAESTRA
                },
                "decision": f.decision,
                "motivo": f.motivo or "",
                "producto": f.existente or "",
                "modelos_no_reconocidos": "; ".join(f.modelos_no_reconocidos),
                "grupo_compartido": f.grupo_compartido or "",
                "compras_veces": len(compra["filas"]) if compra else 0,
                "compras_cantidad": str(compra["cantidad_total"])
                if compra
                else "",
                "_compra": compra,
            }
        )

    def lista(condicion) -> list[dict]:
        return [
            {k: v for k, v in fila.items() if not k.startswith("_")}
            for fila in filas
            if condicion(fila)
        ]

    servicios = lista(lambda x: x["decision"] == "EXCLUIDO_SERVICIO")
    skus_servicios = {
        s["sku_original"].casefold() for s in servicios if s["sku_original"]
    }
    solo_compras = [
        {
            "sku": g["sku"] or "",
            "descripciones": " | ".join(g["descripciones"]),
            "filas_compras": ", ".join(str(n) for n in g["filas"]),
            "veces": len(g["filas"]),
            "cantidad_total": str(g["cantidad_total"]),
            "cantidades_invalidas": g["cantidades_invalidas"],
            "ultima_fecha": max(g["fechas"]) if g["fechas"] else "",
        }
        for g in grupos.values()
        if not (g["sku"] and g["sku"].casefold() in skus_maestra)
    ]
    posibles_duplicados = lista(
        lambda x: x["decision"] in ("DUPLICADO", "POSIBLE_DUPLICADO")
    )
    nombres_parecidos = [
        {
            "nombre": grupo["nombre"],
            "filas": ", ".join(str(n) for n in grupo["filas"]),
            "skus": ", ".join(s or "-" for s in grupo["skus"]),
        }
        for grupo in plan.nombres_parecidos
    ]
    # Las pendientes del archivo y las de un grupo compartido PENDIENTE.
    con_pendientes = {
        f.numero
        for f in plan.filas
        if f.producto and f.producto["modelos_pendientes"]
    }
    pendientes_compat = lista(
        lambda x: bool(x["modelos_pendientes"]) or x["fila"] in con_pendientes
    )
    mal_clasificados = lista(
        lambda x: (
            x["decision"] == "RECHAZADO"
            and x["motivo"].startswith("Clasificacion incorrecta")
        )
    )
    rechazados = lista(
        lambda x: (
            x["decision"] == "RECHAZADO"
            and not x["motivo"].startswith("Clasificacion incorrecta")
        )
    )
    declarado = sum(
        (
            _numero(x["cantidad_inicial"]) or Decimal(0)
            for x in filas
            if x["decision"] in IMPORTABLES
        ),
        Decimal(0),
    )
    secciones = {
        "tabla_maestra": lista(lambda x: True),
        "en_ambos": lista(lambda x: x["_compra"] is not None),
        "solo_inventario": lista(
            lambda x: (
                x["_compra"] is None and x["decision"] != "EXCLUIDO_SERVICIO"
            )
        ),
        "solo_compras": solo_compras,
        "posibles_duplicados": posibles_duplicados,
        "nombres_parecidos": nombres_parecidos,
        "modelos_no_reconocidos": lista(
            lambda x: bool(x["modelos_no_reconocidos"])
        ),
        "compatibilidades_pendientes": pendientes_compat,
        "mal_clasificados": mal_clasificados,
        "rechazados": rechazados,
        "pendientes_de_revision": lista(
            lambda x: x["decision"] == "PENDIENTE_REVISION"
        ),
        "servicios_excluidos": servicios,
        "compras_de_servicios": [
            c
            for c in solo_compras
            if c["sku"] and c["sku"].casefold() in skus_servicios
        ],
    }
    # Todo lo que una persona tiene que resolver antes de importar.
    manual = (
        "RECHAZADO",
        "PENDIENTE_REVISION",
        "POSIBLE_DUPLICADO",
        "DUPLICADO",
    )
    secciones["intervencion_manual"] = lista(
        lambda x: x["decision"] in manual or bool(x["modelos_no_reconocidos"])
    )
    secciones["categorias_a_unificar"] = [
        {
            "categoria_id": c["id"],
            "nombre_actual": c["de"],
            "accion": (
                f"Renombrar a «{c['a']}» (mismo ID: no se rompe ninguna "
                "referencia)"
            ),
        }
        for c in plan.categorias_a_renombrar
    ] + [
        {
            "categoria_id": c["heredada"],
            "nombre_actual": c["nombre_heredado"],
            "accion": f"Unificar a mano con {c['base']}: {c['motivo']}",
        }
        for c in plan.categorias_a_unificar
    ]
    motivos: dict[str, int] = {}
    for x in filas:
        if x["decision"] == "RECHAZADO":
            clave = x["motivo"].split(":")[0].strip().rstrip(".")
            motivos[clave] = motivos.get(clave, 0) + 1
    secciones["motivos_de_rechazo"] = dict(
        sorted(motivos.items(), key=lambda m: (-m[1], m[0]))
    )
    secciones["resumen"] = {
        "filas_tabla_maestra": len(filas),
        "listos_para_importar": sum(
            1 for x in filas if x["decision"] in IMPORTABLES
        ),
        "nuevos": sum(1 for x in filas if x["decision"] == "NUEVO"),
        "ya_existen": sum(1 for x in filas if x["decision"] == "YA_EXISTE"),
        "pendientes_de_revision": len(secciones["pendientes_de_revision"]),
        "posibles_duplicados": len(posibles_duplicados),
        "nombres_parecidos": len(nombres_parecidos),
        "mal_clasificados": len(mal_clasificados),
        "rechazados": len(rechazados),
        "servicios_excluidos": len(servicios),
        "en_ambos": len(secciones["en_ambos"]),
        "solo_inventario": len(secciones["solo_inventario"]),
        "solo_compras": len(solo_compras),
        "con_modelos_no_reconocidos": len(secciones["modelos_no_reconocidos"]),
        "con_compatibilidades_pendientes": len(pendientes_compat),
        "requieren_intervencion_manual": len(secciones["intervencion_manual"]),
        "categorias_a_unificar": len(secciones["categorias_a_unificar"]),
        "cantidad_inicial_declarada_importable": str(declarado),
        "huella_del_plan": plan.huella,
    }
    return secciones


# --- Excel -----------------------------------------------------------------

_HOJAS = (
    ("Tabla maestra", "tabla_maestra"),
    ("En ambos", "en_ambos"),
    ("Solo inventario", "solo_inventario"),
    ("Solo compras", "solo_compras"),
    ("Posibles duplicados", "posibles_duplicados"),
    ("Nombres parecidos", "nombres_parecidos"),
    ("Modelos no reconocidos", "modelos_no_reconocidos"),
    ("Compat. pendientes", "compatibilidades_pendientes"),
    ("Intervención manual", "intervencion_manual"),
    ("Categorías a unificar", "categorias_a_unificar"),
    ("Mal clasificados", "mal_clasificados"),
    ("Rechazados", "rechazados"),
    ("Pendientes revisión", "pendientes_de_revision"),
    ("Servicios excluidos", "servicios_excluidos"),
    ("Compras de servicios", "compras_de_servicios"),
)

_ENCABEZADOS = {
    **{clave: titulo for titulo, clave in TABLA_MAESTRA},
    "fila": "Fila",
    "decision": "Decisión",
    "motivo": "Motivo",
    "producto": "Producto en el catálogo",
    "modelos_no_reconocidos": "Modelos no reconocidos",
    "grupo_compartido": "Grupo de compatibilidad",
    "compras_veces": "Compras (veces, informativo)",
    "compras_cantidad": "Compras (cantidad, informativo, no suma al stock)",
    "sku": "SKU",
    "descripciones": "Descripciones en compras",
    "filas_compras": "Filas del archivo de compras",
    "veces": "Veces",
    "cantidad_total": "Cantidad comprada (informativo)",
    "cantidades_invalidas": "Cantidades ilegibles",
    "ultima_fecha": "Última fecha",
    "nombre": "Nombre comparable",
    "filas": "Filas",
    "skus": "SKUs",
    "categoria_id": "Categoría",
    "nombre_actual": "Nombre actual",
    "accion": "Acción",
}


def escribir_excel(conciliacion: dict, ruta: Path) -> Path:
    """El libro para la revision del negocio: un resumen y una hoja por
    lista, con encabezados en castellano y filtros."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    libro = Workbook()
    resumen = libro.active
    resumen.title = "Resumen"
    resumen.append(["Concepto", "Valor"])
    for clave, valor in conciliacion["resumen"].items():
        resumen.append([clave.replace("_", " ").capitalize(), valor])
    resumen.append([])
    resumen.append(["Motivos de rechazo", "Filas"])
    for celda in resumen[resumen.max_row]:
        celda.font = Font(bold=True)
    for motivo, cantidad in conciliacion.get("motivos_de_rechazo", {}).items():
        resumen.append([motivo, cantidad])
    resumen.append([])
    resumen.append(
        [
            "Nota",
            "Las compras son historicas: se cruzan por SKU exacto solo para "
            "informar y nunca se suman al stock. El saldo de referencia es la "
            "cantidad inicial del inventario, sujeta a conciliacion.",
        ]
    )
    negrita = Font(bold=True)
    fondo = PatternFill("solid", fgColor="DDD6F3")
    for celda in resumen[1]:
        celda.font = negrita
        celda.fill = fondo
    resumen.column_dimensions["A"].width = 42
    resumen.column_dimensions["B"].width = 70

    for titulo, clave in _HOJAS:
        hoja = libro.create_sheet(titulo)
        filas = conciliacion[clave]
        columnas = list(filas[0].keys()) if filas else ["fila"]
        hoja.append([_ENCABEZADOS.get(c, c) for c in columnas])
        for fila in filas:
            hoja.append([fila.get(c, "") for c in columnas])
        for celda in hoja[1]:
            celda.font = negrita
            celda.fill = fondo
        hoja.freeze_panes = "A2"
        if filas:
            hoja.auto_filter.ref = hoja.dimensions
        for indice, columna in enumerate(columnas, start=1):
            ancho = max(
                [len(_ENCABEZADOS.get(columna, columna))]
                + [len(str(f.get(columna, ""))) for f in filas[:200]]
            )
            hoja.column_dimensions[get_column_letter(indice)].width = min(
                max(ancho + 2, 8), 60
            )
    ruta.parent.mkdir(parents=True, exist_ok=True)
    libro.save(ruta)
    return ruta


__all__ = ["COLUMNAS_COMPRAS", "TABLA_MAESTRA", "conciliar", "escribir_excel"]
