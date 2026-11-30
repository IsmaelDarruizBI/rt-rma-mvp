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
)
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
    decision: str  # NUEVO, YA_EXISTE, DUPLICADO, RECHAZADO
    motivo: str | None = None
    producto: dict | None = None
    existente: str | None = None
    modelos_no_reconocidos: list[str] = field(default_factory=list)
    grupo_compartido: str | None = None
    compras_ignoradas: list[str] = field(default_factory=list)


@dataclass
class PlanImportacion:
    filas: list[FilaPlan]
    categorias_a_crear: list[dict]
    marcas_a_crear: list[str]
    huella: str = ""

    def conteos(self) -> dict:
        por = lambda d: sum(1 for f in self.filas if f.decision == d)  # noqa: E731
        return {
            "filas": len(self.filas),
            "nuevos": por("NUEVO"),
            "ya_existen": por("YA_EXISTE"),
            "duplicados_en_archivo": por("DUPLICADO"),
            "rechazados": por("RECHAZADO"),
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


# --- Plan ------------------------------------------------------------------------


def planificar(
    filas: Sequence[dict],
    *,
    productos: Sequence[Insumo],
    categorias: Sequence[CategoriaInsumo],
    fabricantes: Sequence[FabricanteRepuesto],
    modelos: Sequence[ModeloEquipo],
    reglas: Sequence[GrupoCompartido] = (),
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
    claves_existentes = {clave_de_producto(p): p.id for p in productos}
    vistos: dict[tuple, int] = {}
    plan_filas: list[FilaPlan] = []

    def categoria_de(
        clase: ClaseProducto, nombre: str, padre: str | None
    ) -> str:
        clave = (clase, padre, texto_comparable(nombre))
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

    for numero, fila in enumerate(filas, start=2):  # la 1 es el encabezado
        original = (fila.get("descripcion_original") or "").strip()
        compras = sorted(
            c for c in COLUMNAS_DE_COMPRA if (fila.get(c) or "").strip()
        )
        resultado = FilaPlan(
            numero=numero,
            descripcion_original=original,
            decision="RECHAZADO",
            compras_ignoradas=compras,
        )
        plan_filas.append(resultado)
        try:
            clase = ClaseProducto((fila.get("clase") or "").strip().upper())
        except ValueError:
            resultado.motivo = (
                "Clase invalida: REPUESTO, INSUMO o HERRAMIENTA."
            )
            continue
        nombre = " ".join((fila.get("nombre") or "").split())
        nombre_categoria = " ".join((fila.get("categoria") or "").split())
        if not original:
            resultado.motivo = "Falta la descripcion original."
            continue
        if not nombre:
            resultado.motivo = "Falta el nombre."
            continue
        if not nombre_categoria:
            resultado.motivo = f"Falta la categoria de {clase.value}."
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
            "caracteristicas": " ".join(
                (fila.get("caracteristicas") or "").split()
            )
            or None,
            "unidad": (fila.get("unidad") or "").strip() or None,
            "marca_equipo": marca_equipo,
            "modelos_compatibles": sorted(aprobados),
            "modelos_pendientes": sorted(set(pendientes) - set(aprobados)),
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
        if clave in vistos:
            resultado.decision = "DUPLICADO"
            resultado.existente = f"fila {vistos[clave]}"
            resultado.motivo = "Igual a otra fila (diferencias de escritura)."
            continue
        vistos[clave] = numero
        existente = claves_existentes.get(clave)
        if existente is not None:
            resultado.decision = "YA_EXISTE"
            resultado.existente = existente
            resultado.motivo = "Ya esta en el catalogo: se agregan sus compatibilidades nuevas."
            continue
        resultado.decision = "NUEVO"
    # Solo se crea lo que usan las filas aceptadas (nada por una rechazada).
    usadas = {
        f.producto["categoria"]
        for f in plan_filas
        if f.producto and f.decision != "RECHAZADO"
    }
    por_ref = {c["ref"]: c for c in nuevas_cat.values()}
    for ref in list(usadas):
        padre = por_ref.get(ref, {}).get("padre")
        if padre in por_ref:
            usadas.add(padre)
    marcas_usadas = {
        f.producto["fabricante"]
        for f in plan_filas
        if f.producto and f.decision != "RECHAZADO"
    }
    plan = PlanImportacion(
        filas=plan_filas,
        categorias_a_crear=[
            c for c in nuevas_cat.values() if c["ref"] in usadas
        ],
        marcas_a_crear=sorted(
            n for n in nuevas_marcas.values() if f"NUEVA:{n}" in marcas_usadas
        ),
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
        "categorias": [],
        "marcas": [],
        "productos": [],
        "actualizados": [],
    }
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


def _plan_actual(contexto, filas, reglas) -> PlanImportacion:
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
    )


def vista_previa(contexto, *, filas, reglas=()) -> PlanImportacion:
    """El plan contra la base, en una transaccion de solo lectura."""
    with contexto.transaccion():
        contexto.unidad_de_trabajo.restringir_transaccion(solo_lectura=True)
        return _plan_actual(contexto, filas, reglas)


def importar(
    contexto, *, usuario_id: str, filas, reglas=(), huella: str
) -> dict:
    """Aplica el plan autorizado: una transaccion SERIALIZABLE, todo o nada.
    Dentro de la transaccion se recalcula el plan: si su huella no es la
    autorizada (cambio la base o el archivo), no se aplica nada."""
    with contexto.transaccion():
        contexto.unidad_de_trabajo.restringir_transaccion(serializable=True)
        plan = _plan_actual(contexto, filas, reglas)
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
        return {"plan": plan.conteos(), "creados": creados}


__all__ = [
    "COLUMNAS",
    "GrupoCompartido",
    "ImportacionRechazada",
    "PlanImportacion",
    "aplicar",
    "importar",
    "leer_reglas",
    "planificar",
    "vista_previa",
]
