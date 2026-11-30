"""Clasificacion de insumos y compatibilidad con modelos (DEC-AJ-14).

Cada insumo es un repuesto real (SKU) con su stock: la clasificacion no lo
cambia (D-14.1). Se agrega, de forma opcional y gradual (D-14.2, D-14.5):

- **Categoria → Subcategoria:** dos niveles fijos. El insumo guarda el nivel
  mas especifico (``Insumo.categoria_id``); la categoria padre se deriva.
- **Fabricante** (catalogo), **variante** y **codigo del fabricante**.
- **Modelos compatibles** (``Insumo.modelos_compatibles``, codigos MOD del
  mismo catalogo de los precios). Vacio: **universal**, compatible con
  todos los modelos.

Funciones puras para la eleccion de piezas (parte B del bloque 8):

- ``compatible(insumo, modelo_equipo_id)``;
- ``insumos_compatibles(insumos, modelo_equipo_id, categoria_id, ...)``.

Y la validacion y la auditoria de la administracion (permisos de
categorias y de Marcas, VAL-11;
punto 10 de la resolucion de 11.1).
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime

from app.domain.models import (
    CambioConfiguracion,
    CategoriaInsumo,
    ClaseProducto,
    EntidadConfiguracion,
    FabricanteRepuesto,
    Insumo,
    ModeloEquipo,
    Usuario,
)

from . import permisos
from .autorizacion import validar_cambio_de_catalogo
from .configuracion import texto
from .exceptions import PrecondicionInvalidaError

# --- Compatibilidad (pura) ---------------------------------------------------


def es_universal(insumo: Insumo) -> bool:
    """Sin modelos compatibles ni marca del equipo: sirve para todos."""
    return not insumo.modelos_compatibles and not insumo.marca_equipo


def misma_marca(a: str | None, b: str | None) -> bool:
    """Dos marcas iguales sin distinguir mayusculas ni espacios de mas."""
    if not a or not b:
        return False
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


def compatible(
    insumo: Insumo, modelo_equipo_id: str | None, marca: str | None = None
) -> bool:
    """¿El repuesto sirve para un equipo de ese modelo (y esa marca)?

    - Con modelos compatibles (aprobados): solo esos. Las compatibilidades
      pendientes de aprobacion no cuentan (DEC-AJ-52).
    - Sin modelos y con marca del equipo (DEC-AJ-52): todos los modelos de
      esa marca (``marca`` es la del equipo de la Orden).
    - Sin modelos ni marca: universal, siempre.
    - Equipo sin modelo tecnico (``None``): no sirve uno con modelos.
      Elegir otra pieza de la categoria con «compatibilidad no verificada»
      (punto 2 de la resolucion de 11.1) es una excepcion explicita de la
      parte B, no de esta regla.
    """
    if insumo.modelos_compatibles:
        return (
            modelo_equipo_id is not None
            and modelo_equipo_id in insumo.modelos_compatibles
        )
    if insumo.marca_equipo:
        return misma_marca(insumo.marca_equipo, marca)
    return True


def categorias_por_id(
    categorias: Iterable[CategoriaInsumo],
) -> dict[str, CategoriaInsumo]:
    return {c.id: c for c in categorias}


def categoria_padre(
    categoria_id: str | None, categorias: Mapping[str, CategoriaInsumo]
) -> str | None:
    """La categoria de primer nivel de ``categoria_id`` (ella misma si no
    tiene padre). ``None`` si no hay o no existe."""
    if categoria_id is None:
        return None
    categoria = categorias.get(categoria_id)
    if categoria is None:
        return None
    return categoria.padre_id or categoria.id


def en_categoria(
    insumo: Insumo,
    categoria_id: str,
    categorias: Mapping[str, CategoriaInsumo],
) -> bool:
    """¿El insumo pertenece a ``categoria_id``?

    Una categoria incluye a sus subcategorias: un insumo de «Modulos ›
    OLED» esta en «Modulos» y en «OLED». Una subcategoria incluye solo lo
    suyo."""
    if insumo.categoria_id is None:
        return False
    if insumo.categoria_id == categoria_id:
        return True
    return categoria_padre(insumo.categoria_id, categorias) == categoria_id


def insumos_compatibles(
    insumos: Iterable[Insumo],
    modelo_equipo_id: str | None,
    categoria_id: str | None = None,
    *,
    categorias: Iterable[CategoriaInsumo] = (),
    solo_activos: bool = True,
    marca: str | None = None,
) -> list[Insumo]:
    """Los Repuestos que sirven para ese modelo (y esa marca del equipo) y,
    si se indica, de esa categoria o subcategoria, en el orden recibido.
    Insumos y Herramientas no se eligen como pieza (DEC-AJ-54).

    ``categorias`` hace falta solo para filtrar por una categoria de primer
    nivel (incluye sus subcategorias). ``solo_activos``: los insumos dados
    de baja no se ofrecen para elegir."""
    por_id = categorias_por_id(categorias)
    return [
        insumo
        for insumo in insumos
        if (insumo.activo or not solo_activos)
        and insumo.clase is ClaseProducto.REPUESTO
        and compatible(insumo, modelo_equipo_id, marca)
        and (
            categoria_id is None or en_categoria(insumo, categoria_id, por_id)
        )
    ]


# --- Administracion de los catalogos -----------------------------------------


def nombre_limpio(valor: str | None) -> str | None:
    """Sin espacios de mas; vacio es ``None``."""
    return " ".join((valor or "").split()) or None


def _clave_nombre(nombre: str) -> str:
    return " ".join(nombre.split()).casefold()


def _cambios(
    entidad: EntidadConfiguracion,
    anterior: object | None,
    nuevo,
    campos: Sequence[str],
    *,
    usuario: Usuario,
    fecha: datetime,
) -> list[CambioConfiguracion]:
    def valor(objeto, campo: str) -> str | None:
        dato = getattr(objeto, campo)
        return dato.value if isinstance(dato, ClaseProducto) else texto(dato)

    return [
        CambioConfiguracion(
            entidad=entidad,
            clave=nuevo.id,
            campo=campo,
            valor_anterior=valor(anterior, campo) if anterior else None,
            valor_nuevo=valor(nuevo, campo),
            usuario_id=usuario.id,
            fecha=fecha,
        )
        for campo in campos
        if (
            anterior is None
            and valor(nuevo, campo) is not None
            # La Clase por defecto (REPUESTO) no se audita en el alta, como
            # los campos vacios; otra Clase si.
            and not (
                campo == "clase" and nuevo.clase is ClaseProducto.REPUESTO
            )
        )
        or (
            anterior is not None
            and valor(anterior, campo) != valor(nuevo, campo)
        )
    ]


CAMPOS_CATEGORIA = ("nombre", "padre_id", "activo", "clase")
CAMPOS_FABRICANTE = ("nombre", "activo")


def cambios_de_categoria(
    anterior: CategoriaInsumo | None,
    nueva: CategoriaInsumo,
    *,
    existentes: Iterable[CategoriaInsumo],
    usuario: Usuario,
    fecha: datetime,
) -> list[CambioConfiguracion]:
    """Alta o edicion de una categoria o subcategoria, con su auditoria.

    - Dos niveles: el padre de una subcategoria es una categoria vigente sin
      padre. El nivel y el padre no cambian despues del alta (la base lo
      exige tambien): mover una subcategoria reclasificaria en silencio los
      insumos que la tienen.
    - El nombre no se repite entre las categorias, ni entre las
      subcategorias de una misma categoria (sin distinguir mayusculas).
    - Dar de baja una categoria no toca los insumos que la tienen: la
      conservan, pero no se asigna a otros (tampoco sus subcategorias).
    - VAL-11: permisos de categorias por operacion.
    """
    validar_cambio_de_catalogo(
        usuario,
        permisos.CATEGORIAS_INSUMO,
        alta=anterior is None,
        cambiados=(
            campo
            for campo in ("nombre", "activo")
            if anterior is not None
            and getattr(anterior, campo) != getattr(nueva, campo)
        ),
    )
    por_id = categorias_por_id(existentes)
    if anterior is not None and anterior.padre_id != nueva.padre_id:
        raise PrecondicionInvalidaError(
            "Una categoria no cambia de nivel ni de categoria: da de alta "
            "otra y reclasifica los insumos."
        )
    if anterior is not None and anterior.clase is not nueva.clase:
        # DEC-AJ-51: la Clase es fija (la base lo exige tambien).
        raise PrecondicionInvalidaError(
            "Una categoria no cambia de Clase: da de alta otra en la Clase "
            "nueva y reclasifica los productos."
        )
    if anterior is None and nueva.padre_id is not None:
        padre = por_id.get(nueva.padre_id)
        if padre is None:
            raise PrecondicionInvalidaError(
                f"No existe la categoria {nueva.padre_id}."
            )
        if padre.padre_id is not None:
            raise PrecondicionInvalidaError(
                "Solo hay dos niveles: una subcategoria no puede tener "
                "subcategorias."
            )
        if not padre.activo:
            raise PrecondicionInvalidaError(
                f"La categoria {padre.id} ({padre.nombre}) esta dada de "
                "baja: no admite subcategorias nuevas."
            )
        if padre.clase is not nueva.clase:
            raise PrecondicionInvalidaError(
                f"La subcategoria tiene que ser de la Clase de {padre.nombre} "
                f"({padre.clase.value})."
            )
    repetida = next(
        (
            c
            for c in por_id.values()
            if c.id != nueva.id
            and c.padre_id == nueva.padre_id
            and c.clase is nueva.clase
            and _clave_nombre(c.nombre) == _clave_nombre(nueva.nombre)
        ),
        None,
    )
    if repetida is not None:
        donde = (
            f"en {por_id[nueva.padre_id].nombre}"
            if nueva.padre_id in por_id
            else "entre las categorias"
        )
        raise PrecondicionInvalidaError(
            f"Ya existe {repetida.id} «{repetida.nombre}» {donde}."
        )
    cambios = _cambios(
        EntidadConfiguracion.CATEGORIA_INSUMO,
        anterior,
        nueva,
        CAMPOS_CATEGORIA,
        usuario=usuario,
        fecha=fecha,
    )
    if not cambios:
        raise PrecondicionInvalidaError(
            f"La categoria {nueva.id} ya tiene esos valores: no hay cambios."
        )
    return cambios


def cambios_de_fabricante(
    anterior: FabricanteRepuesto | None,
    nuevo: FabricanteRepuesto,
    *,
    existentes: Iterable[FabricanteRepuesto],
    usuario: Usuario,
    fecha: datetime,
) -> list[CambioConfiguracion]:
    """Alta o edicion de un fabricante, con su auditoria. El nombre es
    unico sin distinguir mayusculas. Darlo de baja no toca los insumos.
    VAL-11: permisos de Marcas por operacion."""
    validar_cambio_de_catalogo(
        usuario,
        permisos.MARCAS,
        alta=anterior is None,
        cambiados=(
            campo
            for campo in ("nombre", "activo")
            if anterior is not None
            and getattr(anterior, campo) != getattr(nuevo, campo)
        ),
    )
    repetido = next(
        (
            f
            for f in existentes
            if f.id != nuevo.id
            and _clave_nombre(f.nombre) == _clave_nombre(nuevo.nombre)
        ),
        None,
    )
    if repetido is not None:
        raise PrecondicionInvalidaError(
            f"Ya existe el fabricante {repetido.id} «{repetido.nombre}»."
        )
    cambios = _cambios(
        EntidadConfiguracion.FABRICANTE_REPUESTO,
        anterior,
        nuevo,
        CAMPOS_FABRICANTE,
        usuario=usuario,
        fecha=fecha,
    )
    if not cambios:
        raise PrecondicionInvalidaError(
            f"El fabricante {nuevo.id} ya tiene esos valores: no hay cambios."
        )
    return cambios


# --- Clasificacion de un insumo ----------------------------------------------


def categoria_vigente(
    categoria: CategoriaInsumo, categorias: Mapping[str, CategoriaInsumo]
) -> bool:
    """Vigente ella y, si es subcategoria, su categoria."""
    if not categoria.activo:
        return False
    padre = categorias.get(categoria.padre_id) if categoria.padre_id else None
    return padre is None or padre.activo


def normalizar_modelos(modelos: Iterable[str]) -> tuple[str, ...]:
    """Codigos MOD sin repetir, en mayusculas y ordenados."""
    return tuple(
        sorted({m.strip().upper() for m in modelos if m and m.strip()})
    )


def validar_clasificacion(
    anterior: Insumo | None,
    nuevo: Insumo,
    *,
    categorias: Iterable[CategoriaInsumo],
    fabricantes: Iterable[FabricanteRepuesto],
    modelos: Iterable[ModeloEquipo],
) -> None:
    """La clasificacion y la compatibilidad de un alta o edicion.

    - La categoria, el fabricante y los modelos tienen que existir.
    - Lo que se asigna o se agrega tiene que estar vigente. Lo que el
      insumo ya tenia se conserva aunque se haya dado de baja: la
      clasificacion es gradual y no obliga a corregir todo de una vez.
    """
    por_categoria = categorias_por_id(categorias)
    if nuevo.clase is not ClaseProducto.REPUESTO and (
        nuevo.marca_equipo
        or nuevo.modelos_compatibles
        or nuevo.modelos_pendientes
    ):
        # DEC-AJ-52: la compatibilidad con equipos es de los Repuestos.
        raise PrecondicionInvalidaError(
            f"Un producto de clase {nuevo.clase.value} no tiene marca del "
            "equipo ni modelos compatibles: solo los Repuestos."
        )
    if nuevo.categoria_id is not None:
        categoria = por_categoria.get(nuevo.categoria_id)
        if categoria is None:
            raise PrecondicionInvalidaError(
                f"No existe la categoria {nuevo.categoria_id}."
            )
        if categoria.clase is not nuevo.clase:
            # DEC-AJ-51: la Categoria pertenece a una Clase.
            raise PrecondicionInvalidaError(
                f"La categoria {categoria.id} ({categoria.nombre}) es de "
                f"la clase {categoria.clase.value}: elegi una categoria de "
                f"{nuevo.clase.value}."
            )
        sin_cambio = (
            anterior is not None and anterior.categoria_id == categoria.id
        )
        if not sin_cambio and not categoria_vigente(categoria, por_categoria):
            raise PrecondicionInvalidaError(
                f"La categoria {categoria.id} ({categoria.nombre}) esta dada "
                "de baja: no se asigna a un insumo."
            )
    if nuevo.fabricante_id is not None:
        fabricante = next(
            (f for f in fabricantes if f.id == nuevo.fabricante_id), None
        )
        if fabricante is None:
            raise PrecondicionInvalidaError(
                f"No existe el fabricante {nuevo.fabricante_id}."
            )
        sin_cambio = (
            anterior is not None and anterior.fabricante_id == fabricante.id
        )
        if not sin_cambio and not fabricante.activo:
            raise PrecondicionInvalidaError(
                f"El fabricante {fabricante.id} ({fabricante.nombre}) esta "
                "dado de baja: no se asigna a un insumo."
            )
    por_modelo = {m.id: m for m in modelos}
    previos = (
        set(anterior.modelos_compatibles) | set(anterior.modelos_pendientes)
        if anterior
        else set()
    )
    repetidos = sorted(
        set(nuevo.modelos_compatibles) & set(nuevo.modelos_pendientes)
    )
    if repetidos:
        raise PrecondicionInvalidaError(
            "Un modelo es compatible aprobado o pendiente, no las dos "
            "cosas: " + ", ".join(repetidos) + "."
        )
    todos = (*nuevo.modelos_compatibles, *nuevo.modelos_pendientes)
    desconocidos = [m for m in todos if m not in por_modelo]
    if desconocidos:
        raise PrecondicionInvalidaError(
            "No existen los modelos " + ", ".join(desconocidos) + "."
        )
    de_baja = [
        m for m in todos if m not in previos and not por_modelo[m].activo
    ]
    if de_baja:
        raise PrecondicionInvalidaError(
            "Los modelos "
            + ", ".join(de_baja)
            + " estan dados de baja: no se agregan a la compatibilidad."
        )
    if nuevo.marca_equipo:
        # DEC-AJ-52: con marca del equipo, los modelos son de esa marca.
        otra_marca = sorted(
            m
            for m in todos
            if not misma_marca(por_modelo[m].marca, nuevo.marca_equipo)
        )
        if otra_marca:
            raise PrecondicionInvalidaError(
                "Los modelos "
                + ", ".join(otra_marca)
                + f" no son de la marca {nuevo.marca_equipo}."
            )


def texto_comparable(valor: str | None) -> str:
    """Para comparar escrituras (DEC-AJ-51): sin tildes, sin mayusculas,
    sin signos de puntuacion y con los espacios normalizados. «Batería
    iPhone 12/12 Pro» y «bateria  iphone 12 12-pro» son lo mismo."""
    import re
    import unicodedata

    sin_tildes = "".join(
        c
        for c in unicodedata.normalize("NFKD", valor or "")
        if not unicodedata.combining(c)
    )
    return " ".join(re.sub(r"[^\w]+", " ", sin_tildes.casefold()).split())


def clave_de_producto(insumo: Insumo) -> tuple:
    """Lo que identifica a un producto para no duplicarlo: Clase,
    Categoria, Marca fabricante, nombre y caracteristicas comparables."""
    return (
        insumo.clase,
        insumo.categoria_id,
        insumo.fabricante_id,
        texto_comparable(insumo.nombre),
        texto_comparable(insumo.variante),
    )


def duplicado_de(
    insumo: Insumo, existentes: Iterable[Insumo]
) -> Insumo | None:
    """Otro producto con la misma clave (ver ``clave_de_producto``)."""
    clave = clave_de_producto(insumo)
    return next(
        (
            otro
            for otro in existentes
            if otro.id != insumo.id and clave_de_producto(otro) == clave
        ),
        None,
    )


def exigir_clase_y_categoria(insumo: Insumo) -> None:
    """DEC-AJ-51: todo producto del catalogo v2 tiene Clase y Categoria
    (la Clase siempre esta; la Categoria se exige al darlo de alta o al
    editarlo desde Productos y en la importacion)."""
    if insumo.categoria_id is None:
        raise PrecondicionInvalidaError(
            f"El producto necesita una categoria de {insumo.clase.value}."
        )
