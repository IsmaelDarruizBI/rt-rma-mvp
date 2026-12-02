# ruff: noqa: E501  (mensajes y condiciones largas)
"""Importacion del catalogo de productos normalizado (DEC-AJ-55).

Entrada: un CSV **normalizado** (una fila por producto), que preserva la
descripcion original y separa Clase, Categoria, Nombre, Marca fabricante,
caracteristicas, unidad y compatibilidades. La normalizacion de la fuente
del negocio (``Pedidos para sistema - Hoja 1.csv``) a este formato se
revisa con el negocio: este modulo no deduce categorias, marcas ni
compatibilidades de las descripciones (nunca inventa).

Columnas (``COLUMNAS``); ``modelos`` y ``modelos_pendientes`` separados por
``;`` (codigos ``MOD-…`` o «Marca Modelo Variante»). Columnas de compras
(cantidad, precio, fecha, proveedor) no se importan: las compras
historicas quedan separadas del producto maestro y se informan.

``planificar`` es pura: decide cada fila (NUEVO, YA_EXISTE, DUPLICADO en el
archivo o RECHAZADO), las categorias y marcas a crear, los modelos no
reconocidos y las compatibilidades pendientes (por la columna o por las
reglas de compatibilidades compartidas), con una huella. ``aplicar``
ejecuta el plan con las funciones de la aplicacion (mismas validaciones y
auditoria) en la transaccion del llamador: todo o nada, e idempotente
(repetida, todo es YA_EXISTE y no cambia nada).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.domain.models import (
    CategoriaInsumo,
    ClaseProducto,
    FabricanteRepuesto,
    Insumo,
    ModeloEquipo,
)
from app.services.clasificacion_insumos import (
    clave_de_producto,
    misma_marca,
    texto_comparable,
)

COLUMNAS = (
    # Tabla maestra (cierre del catalogo, 01/12/2026): el SKU y el nombre
    # del inventario se conservan tal cual.
    "sku_original",
    "nombre_original",
    "descripcion_original",
    "clase",
    "categoria",
    "subcategoria",
    "nombre",
    "marca_fabricante",
    "caracteristicas",
    "unidad",
    "marca_equipo",
    "modelos",
    "modelos_pendientes",
    "estado_compatibilidad",
    "observacion",
    # Saldo declarado en el inventario (no las compras) y su fecha; se
    # registra aparte, despues de cargar el catalogo (``registrar_saldos``).
    "cantidad_inicial",
    "fecha_inventario",
    # VALIDADO se importa; cualquier otro valor queda pendiente de revision.
    "estado_validacion",
)
# Una fila con esta «clase» es un servicio de reparacion: no es inventario
# fisico y no se importa.
CLASE_SERVICIO = "SERVICIO"
# Datos de compras que pueden venir en la fuente: no van al producto.
COLUMNAS_DE_COMPRA = (
    "cantidad",
    "precio",
    "costo",
    "fecha",
    "proveedor",
    "pedido",
)


@dataclass(frozen=True)
class GrupoCompartido:
    """Una compatibilidad compartida entre varios modelos (DEC-AJ-52)."""

    nombre: str
    estado: str  # APROBADA o PENDIENTE
    marca: str
    modelos: tuple[str, ...]
    incluye_variantes: bool = False


@dataclass(frozen=True)
class CategoriaBase:
    """Una categoria que tiene que existir (``categorias_base.json``).

    ``palabra_clave`` y ``no_confundir_con``: un producto de la categoria
    ``no_confundir_con`` cuyo nombre o caracteristicas dicen la palabra
    clave esta mal clasificado (por ejemplo, una bateria autoprogramable
    cargada como «Bateria»)."""

    clase: str
    nombre: str
    palabra_clave: str | None = None
    no_confundir_con: str | None = None
    # Nombres heredados que son esta misma categoria («Baterías»): si la
    # base no existe, la heredada se renombra (mismo ID, ninguna referencia
    # se rompe); si existen las dos, se informa para unificarlas a mano. Las
    # filas que usan el nombre heredado van a la base.
    unificar: tuple[str, ...] = ()


def leer_categorias_base(datos: dict) -> list[CategoriaBase]:
    return [
        CategoriaBase(
            clase=c["clase"],
            nombre=c["nombre"],
            palabra_clave=c.get("palabra_clave"),
            no_confundir_con=c.get("no_confundir_con"),
            unificar=tuple(c.get("unificar", ())),
        )
        for c in datos.get("categorias", [])
    ]


def leer_reglas(datos: dict) -> list[GrupoCompartido]:
    return [
        GrupoCompartido(
            nombre=g["nombre"],
            estado=g["estado"],
            marca=g["marca"],
            modelos=tuple(g["modelos"]),
            incluye_variantes=bool(g.get("incluye_variantes")),
        )
        for g in datos.get("grupos", [])
    ]


@dataclass
class FilaPlan:
    numero: int
    descripcion_original: str
    # NUEVO y YA_EXISTE se importan. DUPLICADO y RECHAZADO (con motivo)
    # tambien son del archivo; POSIBLE_DUPLICADO y PENDIENTE_REVISION no se
    # importan y se revisan; EXCLUIDO_SERVICIO no es inventario fisico.
    decision: str
    motivo: str | None = None
    producto: dict | None = None
    existente: str | None = None
    modelos_no_reconocidos: list[str] = field(default_factory=list)
    grupo_compartido: str | None = None
    compras_ignoradas: list[str] = field(default_factory=list)
    sku: str | None = None


@dataclass
class PlanImportacion:
    filas: list[FilaPlan]
    categorias_a_crear: list[dict]
    marcas_a_crear: list[str]
    huella: str = ""
    # Solo informativo: el mismo nombre en filas de otra Clase, Categoria o
    # marca. No se fusionan.
    nombres_parecidos: list[dict] = field(default_factory=list)
    # Categorias heredadas que se renombran a la base (mismo ID) y las que
    # quedan para unificar a mano (existen las dos).
    categorias_a_renombrar: list[dict] = field(default_factory=list)
    categorias_a_unificar: list[dict] = field(default_factory=list)

    def conteos(self) -> dict:
        por = lambda d: sum(1 for f in self.filas if f.decision == d)  # noqa: E731
        return {
            "filas": len(self.filas),
            "nuevos": por("NUEVO"),
            "ya_existen": por("YA_EXISTE"),
            "duplicados_en_archivo": por("DUPLICADO"),
            "rechazados": por("RECHAZADO"),
            "posibles_duplicados": por("POSIBLE_DUPLICADO"),
            "pendientes_de_revision": por("PENDIENTE_REVISION"),
            "servicios_excluidos": por("EXCLUIDO_SERVICIO"),
            "con_modelos_no_reconocidos": sum(
                1 for f in self.filas if f.modelos_no_reconocidos
            ),
            "con_compatibilidad_pendiente": sum(
                1
                for f in self.filas
                if f.producto and f.producto["modelos_pendientes"]
            ),
            "con_datos_de_compra_ignorados": sum(
                1 for f in self.filas if f.compras_ignoradas
            ),
            "categorias_a_crear": len(self.categorias_a_crear),
            "categorias_a_renombrar": len(self.categorias_a_renombrar),
            "categorias_a_unificar": len(self.categorias_a_unificar),
            "marcas_a_crear": len(self.marcas_a_crear),
        }

    def json(self) -> dict:
        no_reconocidos: dict[str, int] = {}
        for fila in self.filas:
            for m in fila.modelos_no_reconocidos:
                no_reconocidos[m] = no_reconocidos.get(m, 0) + 1
        return {
            "huella": self.huella,
            "conteos": self.conteos(),
            "categorias_a_crear": self.categorias_a_crear,
            "categorias_a_renombrar": self.categorias_a_renombrar,
            "categorias_a_unificar": self.categorias_a_unificar,
            "marcas_a_crear": self.marcas_a_crear,
            "modelos_no_reconocidos": dict(sorted(no_reconocidos.items())),
            "rechazados": [
                {
                    "fila": f.numero,
                    "descripcion": f.descripcion_original,
                    "motivo": f.motivo,
                }
                for f in self.filas
                if f.decision == "RECHAZADO"
            ],
            "duplicados": [
                {
                    "fila": f.numero,
                    "descripcion": f.descripcion_original,
                    "de": f.existente,
                    "motivo": f.motivo,
                }
                for f in self.filas
                if f.decision in ("DUPLICADO", "YA_EXISTE")
            ],
            "para_revisar": [
                {
                    "fila": f.numero,
                    "sku": f.sku,
                    "descripcion": f.descripcion_original,
                    "decision": f.decision,
                    "motivo": f.motivo,
                    "de": f.existente,
                }
                for f in self.filas
                if f.decision
                in (
                    "POSIBLE_DUPLICADO",
                    "PENDIENTE_REVISION",
                    "EXCLUIDO_SERVICIO",
                )
            ],
            "nombres_parecidos": self.nombres_parecidos,
            "compatibilidades_pendientes": [
                {
                    "fila": f.numero,
                    "descripcion": f.descripcion_original,
                    "grupo": f.grupo_compartido,
                    "modelos": f.producto["modelos_pendientes"],
                }
                for f in self.filas
                if f.producto and f.producto["modelos_pendientes"]
            ],
            "filas": [f.__dict__ for f in self.filas],
        }


# --- Modelos -------------------------------------------------------------------


def _indice_modelos(modelos: Iterable[ModeloEquipo]) -> dict[str, list[str]]:
    """Clave comparable → codigos MOD (con y sin la marca, y por numero de
    modelo del fabricante)."""
    indice: dict[str, list[str]] = {}

    def agregar(clave: str, codigo: str) -> None:
        if clave:
            lista = indice.setdefault(clave, [])
            if codigo not in lista:
                lista.append(codigo)

    for m in modelos:
        sin_marca = " ".join(p for p in (m.modelo, m.variante) if p)
        agregar(texto_comparable(m.id), m.id)
        agregar(texto_comparable(m.nombre), m.id)
        agregar(texto_comparable(sin_marca), m.id)
        for numero in m.numeros_modelo:
            agregar(texto_comparable(numero), m.id)
    return indice


def _resolver(
    texto: str, indice: dict[str, list[str]], marca: str | None
) -> str | None:
    clave = texto_comparable(texto)
    candidatos = indice.get(clave) or (
        indice.get(texto_comparable(f"{marca} {texto}")) if marca else None
    )
    if candidatos and len(candidatos) == 1:
        return candidatos[0]
    return None


def _partes(valor: str | None) -> list[str]:
    return [p.strip() for p in (valor or "").split(";") if p.strip()]


def _grupo_de(
    codigos: Sequence[str],
    modelos: dict[str, ModeloEquipo],
    reglas: Sequence[GrupoCompartido],
) -> GrupoCompartido | None:
    """El grupo compartido que contiene a todos los modelos de la fila (al
    menos dos). Con ``incluye_variantes``, «Galaxy A13» incluye «Galaxy A13
    5G»."""
    if len(codigos) < 2:
        return None
    for grupo in reglas:
        bases = [texto_comparable(n) for n in grupo.modelos]

        def en_grupo(codigo: str) -> bool:
            m = modelos.get(codigo)
            if m is None or not misma_marca(m.marca, grupo.marca):
                return False
            nombre = texto_comparable(
                " ".join(p for p in (m.modelo, m.variante) if p)
            )
            return any(
                nombre == b
                or (grupo.incluye_variantes and nombre.startswith(b + " "))
                for b in bases
            )

        if all(en_grupo(c) for c in codigos):
            return grupo
    return None


# --- Reglas de las filas -----------------------------------------------------------


def _mal_clasificada(
    clase: ClaseProducto,
    categoria: str,
    texto: str,
    categorias_base: Sequence[CategoriaBase],
) -> str | None:
    """Una fila cargada en la categoria equivocada (por ejemplo, «Bateria
    autoprogramable» como caracteristica de «Bateria»)."""
    comparable = texto_comparable(texto)
    for base in categorias_base:
        if not (base.palabra_clave and base.no_confundir_con):
            continue
        if (
            base.clase == clase.value
            and texto_comparable(categoria)
            == texto_comparable(base.no_confundir_con)
            and texto_comparable(base.palabra_clave) in comparable.split()
        ):
            return (
                f"Clasificacion incorrecta: es «{base.nombre}» (categoria "
                f"propia), no «{base.no_confundir_con}» con la caracteristica "
                f"«{base.palabra_clave}»."
            )
    return None


def _cantidad(valor: str | None) -> Decimal | None:
    texto = (valor or "").strip()
    if not texto:
        return None
    try:
        cantidad = Decimal(texto.replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"Cantidad inicial invalida: {texto}.") from None
    if not cantidad.is_finite() or cantidad < 0:
        raise ValueError(f"Cantidad inicial invalida: {texto}.")
    return cantidad


def _fecha(valor: str | None) -> str | None:
    texto = (valor or "").strip()
    if not texto:
        return None
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, formato).date().isoformat()
        except ValueError:
            continue
    raise ValueError(
        f"Fecha de inventario invalida: {texto} (AAAA-MM-DD o DD/MM/AAAA)."
    )


def _decidir(
    numero, sku, clave, vistos, skus_vistos, por_sku, claves_existentes
):
    """NUEVO, YA_EXISTE, DUPLICADO o POSIBLE_DUPLICADO, con lo que se
    compara y el motivo. Nunca se fusiona por coincidencias parciales: el
    SKU decide; sin SKU, la identidad completa."""
    if sku:
        if sku.casefold() in skus_vistos:
            return (
                "DUPLICADO",
                f"fila {skus_vistos[sku.casefold()]}",
                "SKU repetido en el archivo.",
            )
        skus_vistos[sku.casefold()] = numero
        existente = por_sku.get(sku.casefold())
        if existente is not None:
            if clave_de_producto(existente) != clave:
                # El SKU es de un producto con otra Clase, Categoria, marca o
                # nombre: no se pisa ni se fusiona.
                return (
                    "PENDIENTE_REVISION",
                    existente.id,
                    f"El SKU ya es de {existente.id} «{existente.nombre}» con otra clasificacion o nombre: revisar.",
                )
            return (
                "YA_EXISTE",
                existente.id,
                "Ya esta en el catalogo (mismo SKU): se agregan sus compatibilidades nuevas.",
            )
    if clave in vistos:
        otra_fila, otro_sku = vistos[clave]
        if sku and otro_sku and sku.casefold() != otro_sku.casefold():
            return (
                "POSIBLE_DUPLICADO",
                f"fila {otra_fila}",
                f"Mismos datos que la fila {otra_fila} con otro SKU ({otro_sku}): revisar.",
            )
        return (
            "DUPLICADO",
            f"fila {otra_fila}",
            "Igual a otra fila (diferencias de escritura).",
        )
    vistos[clave] = (numero, sku)
    existente = claves_existentes.get(clave)
    if existente is not None:
        if sku and existente.codigo.casefold() != sku.casefold():
            return (
                "POSIBLE_DUPLICADO",
                existente.id,
                f"Mismos datos que {existente.id} (codigo {existente.codigo}) con otro SKU: revisar.",
            )
        return (
            "YA_EXISTE",
            existente.id,
            "Ya esta en el catalogo: se agregan sus compatibilidades nuevas.",
        )
    return "NUEVO", None, None


def _nombres_parecidos(filas: Sequence[FilaPlan]) -> list[dict]:
    """El mismo nombre en filas de otra Clase, Categoria o marca: solo para
    revisar (no se fusionan)."""
    grupos: dict[str, list[FilaPlan]] = {}
    for f in filas:
        if f.producto and f.decision in (
            "NUEVO",
            "YA_EXISTE",
            "POSIBLE_DUPLICADO",
        ):
            grupos.setdefault(
                texto_comparable(f.producto["nombre"]), []
            ).append(f)
    salida = []
    for nombre, grupo in sorted(grupos.items()):
        distintos = {
            (
                f.producto["clase"],
                f.producto["categoria"],
                f.producto["fabricante"],
            )
            for f in grupo
        }
        if len(grupo) > 1 and len(distintos) > 1:
            salida.append(
                {
                    "nombre": nombre,
                    "filas": [f.numero for f in grupo],
                    "skus": [f.sku for f in grupo],
                }
            )
    return salida


# --- Plan ------------------------------------------------------------------------


def planificar(
    filas: Sequence[dict],
    *,
    productos: Sequence[Insumo],
    categorias: Sequence[CategoriaInsumo],
    fabricantes: Sequence[FabricanteRepuesto],
    modelos: Sequence[ModeloEquipo],
    reglas: Sequence[GrupoCompartido] = (),
    categorias_base: Sequence[CategoriaBase] = (),
) -> PlanImportacion:
    indice = _indice_modelos(modelos)
    por_codigo = {m.id: m for m in modelos}
    # Categorias existentes por (clase, padre, nombre comparable).
    existentes_cat = {
        (c.clase, c.padre_id, texto_comparable(c.nombre)): c.id
        for c in categorias
    }
    nuevas_cat: dict[tuple, dict] = {}
    marcas = {texto_comparable(f.nombre): f.id for f in fabricantes}
    nuevas_marcas: dict[str, str] = {}
    claves_existentes = {clave_de_producto(p): p for p in productos}
    por_sku = {p.codigo.casefold(): p for p in productos}
    vistos: dict[tuple, tuple[int, str | None]] = {}
    skus_vistos: dict[str, int] = {}
    plan_filas: list[FilaPlan] = []

    # Unificacion de categorias heredadas con las base (antes de resolver
    # ninguna fila).
    alias: dict[tuple, str] = {}
    a_renombrar: list[dict] = []
    a_unificar: list[dict] = []
    por_id_cat = {c.id: c for c in categorias}
    for b in categorias_base:
        clase_b = ClaseProducto(b.clase)
        clave_b = (clase_b, None, texto_comparable(b.nombre))
        for heredado in b.unificar:
            clave_h = (clase_b, None, texto_comparable(heredado))
            alias[clave_h] = texto_comparable(b.nombre)
            id_h = existentes_cat.get(clave_h)
            if id_h is None:
                continue
            if clave_b in existentes_cat:
                a_unificar.append(
                    {
                        "base": existentes_cat[clave_b],
                        "heredada": id_h,
                        "nombre_heredado": por_id_cat[id_h].nombre,
                        "motivo": (
                            f"Existen «{b.nombre}» y «{por_id_cat[id_h].nombre}»: "
                            "pasar los productos a la base y desactivar la heredada."
                        ),
                    }
                )
            else:
                existentes_cat[clave_b] = id_h
                a_renombrar.append(
                    {
                        "id": id_h,
                        "de": por_id_cat[id_h].nombre,
                        "a": b.nombre,
                        "activo": por_id_cat[id_h].activo,
                    }
                )

    def categoria_de(
        clase: ClaseProducto, nombre: str, padre: str | None
    ) -> str:
        comparable = texto_comparable(nombre)
        if padre is None:
            comparable = alias.get((clase, None, comparable), comparable)
        clave = (clase, padre, comparable)
        if clave in existentes_cat:
            return existentes_cat[clave]
        if clave not in nuevas_cat:
            nuevas_cat[clave] = {
                "ref": f"NUEVA-{len(nuevas_cat) + 1}",
                "clase": clase.value,
                "nombre": " ".join(nombre.split()),
                "padre": padre,
            }
        return nuevas_cat[clave]["ref"]

    # Las categorias base existen siempre (se crean si faltan).
    base_refs = {
        categoria_de(ClaseProducto(b.clase), b.nombre, None)
        for b in categorias_base
    }

    for numero, fila in enumerate(filas, start=2):  # la 1 es el encabezado
        original = (
            fila.get("nombre_original")
            or fila.get("descripcion_original")
            or ""
        ).strip()
        sku = (fila.get("sku_original") or "").strip() or None
        compras = sorted(
            c for c in COLUMNAS_DE_COMPRA if (fila.get(c) or "").strip()
        )
        resultado = FilaPlan(
            numero=numero,
            descripcion_original=original,
            decision="RECHAZADO",
            compras_ignoradas=compras,
            sku=sku,
        )
        plan_filas.append(resultado)
        if (fila.get("clase") or "").strip().upper() == CLASE_SERVICIO:
            resultado.decision = "EXCLUIDO_SERVICIO"
            resultado.motivo = (
                "Servicio de reparacion: no es inventario fisico."
            )
            continue
        try:
            clase = ClaseProducto((fila.get("clase") or "").strip().upper())
        except ValueError:
            resultado.motivo = (
                "Clase invalida: REPUESTO, INSUMO o HERRAMIENTA."
            )
            continue
        nombre = " ".join((fila.get("nombre") or original).split())
        nombre_categoria = " ".join((fila.get("categoria") or "").split())
        caracteristicas = " ".join((fila.get("caracteristicas") or "").split())
        if not original:
            resultado.motivo = "Falta el nombre original."
            continue
        if not nombre:
            resultado.motivo = "Falta el nombre."
            continue
        if not nombre_categoria:
            resultado.motivo = f"Falta la categoria de {clase.value}."
            continue
        mal = _mal_clasificada(
            clase,
            nombre_categoria,
            " ".join((nombre, original, caracteristicas)),
            categorias_base,
        )
        if mal is not None:
            resultado.motivo = mal
            continue
        try:
            cantidad_inicial = _cantidad(fila.get("cantidad_inicial"))
            fecha_inventario = _fecha(fila.get("fecha_inventario"))
        except ValueError as error:
            resultado.motivo = str(error)
            continue
        if cantidad_inicial is not None and fecha_inventario is None:
            resultado.motivo = (
                "Falta la fecha del inventario de la cantidad inicial."
            )
            continue
        categoria = categoria_de(clase, nombre_categoria, None)
        sub = " ".join((fila.get("subcategoria") or "").split())
        if sub:
            categoria = categoria_de(clase, sub, categoria)
        marca_fab = " ".join((fila.get("marca_fabricante") or "").split())
        fabricante = None
        if marca_fab:
            fabricante = marcas.get(texto_comparable(marca_fab))
            if fabricante is None:
                fabricante = nuevas_marcas.setdefault(
                    texto_comparable(marca_fab), marca_fab
                )
                fabricante = f"NUEVA:{fabricante}"
        marca_equipo = (
            " ".join((fila.get("marca_equipo") or "").split()) or None
        )
        aprobados: list[str] = []
        pendientes: list[str] = []
        no_reconocidos: list[str] = []
        for destino, columna in (
            (aprobados, "modelos"),
            (pendientes, "modelos_pendientes"),
        ):
            for texto in _partes(fila.get(columna)):
                codigo = _resolver(texto, indice, marca_equipo)
                if codigo is None:
                    no_reconocidos.append(texto)
                elif codigo not in destino:
                    destino.append(codigo)
        if clase is not ClaseProducto.REPUESTO and (
            marca_equipo or aprobados or pendientes or no_reconocidos
        ):
            resultado.motivo = (
                f"Un {clase.value} no tiene marca del equipo ni modelos: "
                "solo los Repuestos."
            )
            continue
        if marca_equipo:
            otra = [
                c
                for c in aprobados + pendientes
                if not misma_marca(por_codigo[c].marca, marca_equipo)
            ]
            if otra:
                resultado.motivo = f"Modelos de otra marca que {marca_equipo}: {', '.join(otra)}."
                continue
        estado = (fila.get("estado_compatibilidad") or "").strip().upper()
        grupo = _grupo_de(aprobados, por_codigo, reglas)
        if grupo is not None:
            resultado.grupo_compartido = grupo.nombre
            if grupo.estado == "PENDIENTE":
                estado = "PENDIENTE"
        if estado == "PENDIENTE":
            pendientes = sorted(set(pendientes) | set(aprobados))
            aprobados = []
        producto = {
            "clase": clase.value,
            "categoria": categoria,
            "nombre": nombre,
            "fabricante": fabricante,
            "caracteristicas": caracteristicas or None,
            "unidad": (fila.get("unidad") or "").strip() or None,
            "marca_equipo": marca_equipo,
            "modelos_compatibles": sorted(aprobados),
            "modelos_pendientes": sorted(set(pendientes) - set(aprobados)),
            # El SKU original es el codigo del producto (INS-NNN es su clave).
            "codigo": sku,
            "nombre_original": original,
            "cantidad_inicial": (
                None if cantidad_inicial is None else str(cantidad_inicial)
            ),
            "fecha_inventario": fecha_inventario,
        }
        resultado.producto = producto
        resultado.modelos_no_reconocidos = no_reconocidos
        clave = (
            clase,
            categoria,
            fabricante,
            texto_comparable(nombre),
            texto_comparable(producto["caracteristicas"]),
        )
        resultado.decision, resultado.existente, resultado.motivo = _decidir(
            numero, sku, clave, vistos, skus_vistos, por_sku, claves_existentes
        )
        estado_validacion = (
            (fila.get("estado_validacion") or "").strip().upper()
        )
        if resultado.decision in (
            "NUEVO",
            "YA_EXISTE",
        ) and estado_validacion not in (
            "",
            "VALIDADO",
        ):
            resultado.decision = "PENDIENTE_REVISION"
            resultado.motivo = f"Estado de validacion: {estado_validacion}."
    # Solo se crea lo que usan las filas aceptadas (nada por una rechazada).
    importables = ("NUEVO", "YA_EXISTE")
    usadas = {
        f.producto["categoria"]
        for f in plan_filas
        if f.producto and f.decision in importables
    } | base_refs
    por_ref = {c["ref"]: c for c in nuevas_cat.values()}
    for ref in list(usadas):
        padre = por_ref.get(ref, {}).get("padre")
        if padre in por_ref:
            usadas.add(padre)
    marcas_usadas = {
        f.producto["fabricante"]
        for f in plan_filas
        if f.producto and f.decision in importables
    }
    plan = PlanImportacion(
        filas=plan_filas,
        categorias_a_crear=[
            c for c in nuevas_cat.values() if c["ref"] in usadas
        ],
        marcas_a_crear=sorted(
            n for n in nuevas_marcas.values() if f"NUEVA:{n}" in marcas_usadas
        ),
        nombres_parecidos=_nombres_parecidos(plan_filas),
        categorias_a_renombrar=a_renombrar,
        categorias_a_unificar=a_unificar,
    )
    plan.huella = hashlib.sha256(
        json.dumps(
            {k: v for k, v in plan.json().items() if k != "huella"},
            sort_keys=True,
            ensure_ascii=False,
            default=str,
        ).encode("utf-8")
    ).hexdigest()
    return plan


# --- Aplicacion ------------------------------------------------------------------


def aplicar(contexto, *, usuario_id: str, plan: PlanImportacion) -> dict:
    """Ejecuta el plan en la transaccion del llamador (todo o nada), con
    las funciones de la aplicacion: mismas validaciones y auditoria."""
    from .clasificacion_insumos import (
        guardar_categoria_insumo,
        guardar_fabricante_repuesto,
    )
    from .productos import guardar_producto

    referencias: dict[str, str] = {}
    creadas = {
        "renombradas": [],
        "categorias": [],
        "marcas": [],
        "productos": [],
        "actualizados": [],
    }
    for categoria in plan.categorias_a_renombrar:
        # Mismo ID: los productos, subcategorias y requisitos siguen igual.
        guardar_categoria_insumo(
            contexto,
            usuario_id=usuario_id,
            codigo=categoria["id"],
            nombre=categoria["a"],
            activo=categoria["activo"],
            nuevo=False,
        )
        creadas["renombradas"].append(categoria["id"])
    for categoria in plan.categorias_a_crear:
        padre = categoria["padre"]
        nueva = guardar_categoria_insumo(
            contexto,
            usuario_id=usuario_id,
            nombre=categoria["nombre"],
            padre_id=referencias.get(padre, padre),
            clase=categoria["clase"],
            nuevo=True,
        )
        referencias[categoria["ref"]] = nueva.id
        creadas["categorias"].append(nueva.id)
    for nombre in plan.marcas_a_crear:
        nueva = guardar_fabricante_repuesto(
            contexto, usuario_id=usuario_id, nombre=nombre, nuevo=True
        )
        referencias[f"NUEVA:{nombre}"] = nueva.id
        creadas["marcas"].append(nueva.id)
    actuales = {p.id: p for p in contexto.catalogos.listar_insumos()}
    for fila in plan.filas:
        if fila.decision not in ("NUEVO", "YA_EXISTE"):
            continue
        p = fila.producto
        datos = {
            "usuario_id": usuario_id,
            "nombre": p["nombre"],
            "clase": p["clase"],
            "categoria_id": referencias.get(p["categoria"], p["categoria"]),
            "fabricante_id": referencias.get(p["fabricante"], p["fabricante"]),
            "caracteristicas": p["caracteristicas"],
            "unidad": p["unidad"],
            "marca_equipo": p["marca_equipo"],
        }
        if fila.decision == "NUEVO":
            guardado = guardar_producto(
                contexto,
                nuevo=True,
                codigo=p["codigo"],
                modelos_compatibles=p["modelos_compatibles"],
                modelos_pendientes=p["modelos_pendientes"],
                **datos,
            )
            creadas["productos"].append(guardado.producto.id)
            continue
        # YA_EXISTE: solo se agregan compatibilidades nuevas (nunca se quitan).
        actual = actuales[fila.existente]
        aprobados = sorted(
            set(actual.modelos_compatibles) | set(p["modelos_compatibles"])
        )
        pendientes = sorted(
            (set(actual.modelos_pendientes) | set(p["modelos_pendientes"]))
            - set(aprobados)
        )
        if aprobados == sorted(
            actual.modelos_compatibles
        ) and pendientes == sorted(actual.modelos_pendientes):
            continue
        # Lo demas queda como esta en el catalogo (no se reescribe).
        guardar_producto(
            contexto,
            usuario_id=usuario_id,
            nuevo=False,
            clave=actual.id,
            nombre=actual.nombre,
            clase=actual.clase,
            categoria_id=actual.categoria_id,
            fabricante_id=actual.fabricante_id,
            caracteristicas=actual.variante,
            unidad=actual.unidad,
            marca_equipo=actual.marca_equipo or p["marca_equipo"],
            modelos_compatibles=aprobados,
            modelos_pendientes=pendientes,
            activo=actual.activo,
        )
        creadas["actualizados"].append(actual.id)
    return creadas


# --- Vista previa e importacion (transaccionales) ----------------------------


class ImportacionRechazada(Exception):
    """La importacion no se aplico (nada se escribio)."""


def _plan_actual(
    contexto, filas, reglas, categorias_base=()
) -> PlanImportacion:
    return planificar(
        filas,
        productos=contexto.catalogos.listar_insumos(),
        categorias=contexto.operativa.listar_categorias_insumo(),
        fabricantes=contexto.operativa.listar_fabricantes_repuesto(),
        modelos=(
            contexto.modelos_equipo.listar_modelos()
            if contexto.modelos_equipo is not None
            else []
        ),
        reglas=reglas,
        categorias_base=categorias_base,
    )


def vista_previa(
    contexto, *, filas, reglas=(), categorias_base=()
) -> PlanImportacion:
    """El plan contra la base, en una transaccion de solo lectura."""
    with contexto.transaccion():
        contexto.unidad_de_trabajo.restringir_transaccion(solo_lectura=True)
        return _plan_actual(contexto, filas, reglas, categorias_base)


def _auditar(
    contexto, usuario_id: str, operacion: str, resumen: dict, huella: str
) -> None:
    """Una accion de Administracion con el resumen, en la misma
    transaccion (solo PostgreSQL; la persistencia JSON no la registra)."""
    conexion = getattr(contexto.unidad_de_trabajo, "_conexion_actual", None)
    if conexion is None:
        return
    conexion().execute(
        "insert into rma.accion_usuario (usuario_id, rol_codigo, operacion, resultado, respuesta, huella)"
        " select u.id, 'ADMINISTRADOR', %s, 'CONFIRMADA', %s::jsonb, %s from rma.usuario u where u.codigo = %s",
        (
            operacion,
            json.dumps(resumen, ensure_ascii=False, default=str),
            huella,
            usuario_id,
        ),
    )


def importar(
    contexto,
    *,
    usuario_id: str,
    filas,
    reglas=(),
    huella: str,
    categorias_base=(),
    auditoria: dict | None = None,
) -> dict:
    """Aplica el plan autorizado: una transaccion SERIALIZABLE, todo o nada.
    Dentro de la transaccion se recalcula el plan: si su huella no es la
    autorizada (cambio la base o el archivo), no se aplica nada."""
    with contexto.transaccion():
        contexto.unidad_de_trabajo.restringir_transaccion(serializable=True)
        _esperar_conciliaciones(contexto)
        plan = _plan_actual(contexto, filas, reglas, categorias_base)
        if plan.huella != huella:
            raise ImportacionRechazada(
                f"La vista previa actual tiene la huella {plan.huella} y la "
                f"autorizada es {huella}: no se aplico nada."
            )
        if plan.conteos()["rechazados"]:
            raise ImportacionRechazada(
                "Hay filas rechazadas: corregilas en el archivo y repeti la "
                "vista previa. No se aplico nada."
            )
        creados = aplicar(contexto, usuario_id=usuario_id, plan=plan)
        if auditoria is not None:
            _auditar(
                contexto,
                usuario_id,
                "IMPORTACION_CATALOGO_PRODUCTOS",
                {
                    **auditoria,
                    "conteos": plan.conteos(),
                    "productos": len(creados.get("productos", [])),
                },
                huella,
            )
        return {"plan": plan.conteos(), "creados": creados}


# --- Saldos iniciales (despues de cargar el catalogo) ---------------------------


def referencia_inventario(fecha: str) -> str:
    """La referencia del INGRESO del saldo inicial (una por producto y
    fecha: la base no deja repetirla, asi que registrar es idempotente)."""
    return f"INV-INICIAL-{fecha}"


def planificar_saldos(plan: PlanImportacion, productos, movimientos) -> dict:
    """Que hacer con cada cantidad inicial declarada (nunca las compras).

    El producto sale del plan contra la base: la fila tiene que estar
    YA_EXISTE (el catalogo ya se cargo). REGISTRAR: sin stock ni
    movimientos; se registra un INGRESO auditado. YA_REGISTRADO: ya tiene
    ese INGRESO. CONCILIAR: tiene stock, movimientos o control por lote; no
    se registra y se informa la diferencia. SIN_PRODUCTO: el catalogo
    todavia no esta cargado. CERO: la cantidad declarada es cero."""
    por_id = {p.id: p for p in productos}
    con_referencia: set[tuple[str, str]] = set()
    con_movimientos: set[str] = set()
    for m in movimientos:
        if m.tipo.value == "INGRESO" and (m.referencia or "").startswith(
            "INV-INICIAL-"
        ):
            con_referencia.add((m.insumo_id, m.referencia.casefold()))
        else:
            con_movimientos.add(m.insumo_id)
    lineas = []
    for f in plan.filas:
        if f.decision not in ("NUEVO", "YA_EXISTE") or not f.producto:
            continue
        if f.producto["cantidad_inicial"] is None:
            continue
        cantidad = Decimal(f.producto["cantidad_inicial"])
        referencia = referencia_inventario(f.producto["fecha_inventario"])
        producto = (
            por_id.get(f.existente) if f.decision == "YA_EXISTE" else None
        )
        linea = {
            "fila": f.numero,
            "sku": f.sku,
            "producto": producto.id if producto else None,
            "declarada": str(cantidad),
            "actual": str(producto.stock_fisico) if producto else None,
            "fecha": f.producto["fecha_inventario"],
            "referencia": referencia,
        }
        if producto is None:
            linea["accion"] = "SIN_PRODUCTO"
        elif (producto.id, referencia.casefold()) in con_referencia:
            linea["accion"] = "YA_REGISTRADO"
        elif cantidad == 0:
            linea["accion"] = "CERO"
        elif (
            producto.stock_fisico != 0
            or producto.id in con_movimientos
            or producto.control.value != "SIN_LOTE"
        ):
            linea["accion"] = "CONCILIAR"
        else:
            linea["accion"] = "REGISTRAR"
        lineas.append(linea)
    conteos: dict[str, int] = {}
    for linea in lineas:
        conteos[linea["accion"]] = conteos.get(linea["accion"], 0) + 1
    contenido = {"lineas": lineas, "conteos": dict(sorted(conteos.items()))}
    contenido["huella"] = hashlib.sha256(
        json.dumps(contenido, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    return contenido


def _saldos_actuales(contexto, filas, reglas, categorias_base) -> dict:
    plan = _plan_actual(contexto, filas, reglas, categorias_base)
    return planificar_saldos(
        plan,
        contexto.catalogos.listar_insumos(),
        contexto.catalogos.listar_movimientos_stock(),
    )


def vista_previa_saldos(
    contexto, *, filas, reglas=(), categorias_base=()
) -> dict:
    with contexto.transaccion():
        contexto.unidad_de_trabajo.restringir_transaccion(solo_lectura=True)
        return _saldos_actuales(contexto, filas, reglas, categorias_base)


def _esperar_conciliaciones(contexto) -> None:
    """QA etapa 3, F6: antes de tocar productos, el cerrojo compartido de
    la conciliacion de inventario (el mismo orden que ella: cerrojo y
    despues productos). Si una conciliacion lo actualizo mientras tanto,
    esta transaccion SERIALIZABLE falla por serializacion y se reintenta."""
    conciliaciones = getattr(contexto, "conciliaciones", None)
    if conciliaciones is not None:
        conciliaciones.esperar_conciliaciones()


def _exigir_carga_inicial_abierta(contexto) -> None:
    """DEC-AJ-68: la carga inicial es un evento unico. Registrada como
    CONC-0000, un INGRESO ``INV-INICIAL-…`` nuevo quedaria sin vincular y
    bloquearia toda conciliacion posterior; los ingresos posteriores se
    registran con su origen real. La base tambien lo rechaza (trigger)."""
    conciliaciones = getattr(contexto, "conciliaciones", None)
    if conciliaciones is None:
        return
    # QA etapa 3, F1: cerrada con cualquier conciliacion, no solo con
    # CONC-0000 (una primera conciliacion comun tambien la cierra).
    previas = conciliaciones.conciliaciones_previas()
    if previas:
        raise ImportacionRechazada(
            f"Ya hay conciliaciones de inventario ({previas[0].codigo}): la "
            "carga inicial está cerrada y no se registran saldos iniciales "
            "nuevos. Registrá cada ingreso con su origen real (compra, "
            "devolución o ajuste). No se registro nada."
        )


def registrar_saldos(
    contexto,
    *,
    usuario_id: str,
    filas,
    reglas=(),
    categorias_base=(),
    huella: str,
    auditoria: dict | None = None,
) -> dict:
    """Registra los saldos REGISTRAR como INGRESO auditados (motivo y
    referencia del inventario), todo o nada y con la huella autorizada."""
    from .inventario import registrar_ingreso_stock

    with contexto.transaccion():
        contexto.unidad_de_trabajo.restringir_transaccion(serializable=True)
        _esperar_conciliaciones(contexto)
        _exigir_carga_inicial_abierta(contexto)
        saldos = _saldos_actuales(contexto, filas, reglas, categorias_base)
        if saldos["huella"] != huella:
            raise ImportacionRechazada(
                f"Los saldos actuales tienen la huella {saldos['huella']} y la "
                f"autorizada es {huella}: no se registro nada."
            )
        registrados = []
        for linea in saldos["lineas"]:
            if linea["accion"] != "REGISTRAR":
                continue
            registrar_ingreso_stock(
                contexto,
                insumo_id=linea["producto"],
                usuario_id=usuario_id,
                cantidad=Decimal(linea["declarada"]),
                motivo=f"Saldo inicial del inventario declarado al {linea['fecha']}",
                referencia=linea["referencia"],
                carga_inicial=True,
            )
            registrados.append(linea["producto"])
        if auditoria is not None and registrados:
            _auditar(
                contexto,
                usuario_id,
                "SALDOS_INICIALES_CATALOGO",
                {
                    **auditoria,
                    "conteos": saldos["conteos"],
                    "registrados": len(registrados),
                },
                huella,
            )
        return {"registrados": registrados, "conteos": saldos["conteos"]}


__all__ = [
    "CLASE_SERVICIO",
    "COLUMNAS",
    "CategoriaBase",
    "leer_categorias_base",
    "planificar_saldos",
    "referencia_inventario",
    "registrar_saldos",
    "vista_previa_saldos",
    "GrupoCompartido",
    "ImportacionRechazada",
    "PlanImportacion",
    "aplicar",
    "importar",
    "leer_reglas",
    "planificar",
    "vista_previa",
]
