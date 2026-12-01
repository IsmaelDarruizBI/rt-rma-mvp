/**
 * Configuración → Productos (catálogo v2, DEC-AJ-51 a 54).
 *
 * Producto → Clase (Repuesto, Insumo o Herramienta) → Categoría de esa
 * Clase. La tabla se consulta, se busca y se filtra por Clase, Categoría,
 * Marca y Modelo; al seleccionar una fila se ofrece «Editar producto», con
 * todos sus datos: nombre, Clase, Categoría, Marca fabricante,
 * características, unidad, compatibilidades (solo Repuestos: marca del
 * equipo y modelos aprobados o pendientes), vigencia, y control por lote,
 * stock mínimo y precio (este, solo con PRECIOS_GESTIONAR).
 *
 * El cambio de Clase se permite aunque el producto tenga historial: se
 * avisa antes qué pasa (DEC-AJ-53) y el backend lo resuelve en una sola
 * operación, auditada.
 */

import { useCallback, useEffect, useMemo, useState } from "react";

import { get, post, put } from "../../api/client";
import { EncabezadoListado, FormularioModal, Mensajes, mensajeDe, useComando } from "../../components/FormularioModal";
import { useClasificacionInsumos } from "../../components/SelectorInsumo";
import { Boton, Campo, colores, estiloInput, importe } from "../../components/ui";
import { puede } from "../../lib/roles";
import type { Usuario } from "../../types/api";
import {
  type ClasificacionInsumos,
  nombreCategoria,
  nombreFabricante,
  nombreModeloClasificacion,
  opcionesCategoria,
} from "../inventario/clasificacion";
import { type ControlInsumo, NOMBRE_CONTROL } from "../inventario/lotes";
import { leerStockMinimo } from "../inventario/stockMinimo";
import { AccionesCatalogo, TextoVigente } from "./EliminarCatalogo";
import { operacionesPermitidas } from "./catalogos";
import { conElemento, precioValido } from "./listados";
import {
  CLASES,
  type ClaseProducto,
  type DatosProducto,
  type FiltroProductos,
  NOMBRE_CLASE,
  PRODUCTO_NUEVO,
  type Producto,
  REGLA_CLASE,
  avisoCambioDeClase,
  categoriasDeClase,
  conClase,
  cuerpoProducto,
  datosDeProducto,
  filtrarProductos,
  problemaDelProducto,
} from "./catalogoProductos";
import { SelectorModelos } from "./SelectorModelos";

interface Guardado {
  producto: Producto;
  ordenes_revisadas: string[];
  tipos_actualizados: string[];
}

const celda = { padding: "0.25rem 0.8rem 0.25rem 0" } as const;

export function ProductosAdmin({ actor }: { actor: Usuario }) {
  const [datos, setDatos] = useState<{ editable: boolean; productos: Producto[] } | null>(null);
  const [seleccion, setSeleccion] = useState<string | null>(null);
  const [ventana, setVentana] = useState<{ producto: Producto | null; datos: DatosProducto } | null>(null);
  const [filtro, setFiltro] = useState<FiltroProductos>({ soloVigentes: false });
  const { error, setError, aviso, setAviso, ocupado, ejecutar } = useComando();
  const editaPrecio = puede(actor, "PRECIOS_GESTIONAR", ["ADMINISTRADOR"]);
  const permitidas = operacionesPermitidas(actor, "INSUMO");
  const clasificacion = useClasificacionInsumos();

  const cargar = useCallback(() => {
    get<{ editable: boolean; productos: Producto[] }>("/api/admin/products")
      .then(setDatos)
      .catch((causa: unknown) => setError(mensajeDe(causa)));
  }, [setError]);
  useEffect(cargar, [cargar]);

  const visibles = useMemo(
    () => (datos ? filtrarProductos(datos.productos, filtro, clasificacion) : []),
    [datos, filtro, clasificacion],
  );

  if (!datos) return <Mensajes error={error} aviso={aviso} />;
  const seleccionado = datos.productos.find((p) => p.id === seleccion) ?? null;
  const puedeEditar = datos.editable && (permitidas.editar || permitidas.desactivar);

  const guardado = (resultado: Guardado, texto: string) => {
    setDatos((actual) => actual && { ...actual, productos: conElemento(actual.productos, resultado.producto, (p) => p.id) });
    setSeleccion(resultado.producto.id);
    setError(null);
    const revisado = [
      resultado.ordenes_revisadas.length
        ? ` Se revisó la pieza elegida en ${resultado.ordenes_revisadas.join(", ")}.`
        : "",
      resultado.tipos_actualizados.length
        ? ` Se quitó de los repuestos previstos de ${resultado.tipos_actualizados.join(", ")}.`
        : "",
    ].join("");
    setAviso(texto + revisado);
  };
  const editar = (producto: Producto) => setVentana({ producto, datos: datosDeProducto(producto) });

  const problema = ventana ? problemaDelProducto(ventana.datos, clasificacion) : null;
  const minimo = leerStockMinimo(ventana?.datos.stock_minimo ?? "");
  const precio = ventana?.datos.precio.trim() ?? "";
  const listo = ventana !== null && problema === null && minimo.error === null && (precio === "" || precioValido(precio));
  const cambiar = (cambios: Partial<DatosProducto>) =>
    ventana && setVentana({ ...ventana, datos: { ...ventana.datos, ...cambios } });

  return (
    <section>
      <EncabezadoListado
        titulo="Productos"
        nuevo={datos.editable && permitidas.crear ? "Nuevo producto" : undefined}
        onNuevo={() => setVentana({ producto: null, datos: PRODUCTO_NUEVO })}
      />
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
        Cada producto es de una Clase y de una Categoría de esa Clase. Solo los Repuestos se reservan y se
        descuentan por trabajo; Insumos y Herramientas registran compras e ingresos. El stock cambia solo con
        movimientos del inventario.
      </p>
      <Mensajes error={error} aviso={aviso} />
      <FiltrosProductos filtro={filtro} onCambiar={setFiltro} clasificacion={clasificacion} />
      <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", margin: "0.4rem 0", flexWrap: "wrap" }}>
        <Boton disabled={!seleccionado || !puedeEditar || ocupado} onClick={() => seleccionado && editar(seleccionado)}>
          Editar producto
        </Boton>
        <span style={{ fontSize: "0.8rem", color: colores.suave }}>
          {seleccionado
            ? `Seleccionado: ${seleccionado.id} ${seleccionado.nombre}`
            : "Seleccioná una fila para editarla."}{" "}
          · {visibles.length} de {datos.productos.length} productos
        </span>
      </div>
      <div style={{ overflowX: "auto" }}>
        <table aria-label="Productos" style={{ borderCollapse: "collapse", fontSize: "0.85rem", minWidth: 980 }}>
          <thead>
            <tr>
              {["", "Código", "Nombre", "Clase", "Categoría", "Marca", "Características", "Equipo", "Unidad", "Stock", "Precio", "Vigente", ""].map(
                (t, i) => (
                  <th key={`${t}-${i}`} style={{ textAlign: "left", ...celda }}>
                    {t}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {visibles.map((p) => {
              const elegido = p.id === seleccion;
              return (
                <tr
                  key={p.id}
                  aria-selected={elegido}
                  onClick={() => setSeleccion(p.id)}
                  onDoubleClick={() => puedeEditar && editar(p)}
                  style={{ cursor: "pointer", background: elegido ? "#eff6ff" : undefined }}
                >
                  <td style={celda}>
                    <input
                      type="radio"
                      name="producto"
                      aria-label={`Seleccionar ${p.id}`}
                      checked={elegido}
                      onChange={() => setSeleccion(p.id)}
                    />
                  </td>
                  <td style={celda}>
                    {p.id}
                    {p.heredado && (
                      <div style={{ fontSize: "0.7rem", color: colores.alerta }} title="Catálogo anterior (VAL-41)">
                        heredado
                      </div>
                    )}
                  </td>
                  <td style={celda}>{p.nombre}</td>
                  <td style={celda}>{NOMBRE_CLASE[p.clase]}</td>
                  <td style={celda}>
                    {nombreCategoria(p.categoria_id, clasificacion) ?? (
                      <span style={{ color: colores.alerta }}>Sin categoría</span>
                    )}
                  </td>
                  <td style={celda}>{nombreFabricante(p.fabricante_id, clasificacion) ?? "—"}</td>
                  <td style={celda}>{p.variante || "—"}</td>
                  <td style={celda}>
                    <TextoEquipo producto={p} clasificacion={clasificacion} />
                  </td>
                  <td style={celda}>{p.unidad ?? "—"}</td>
                  <td style={{ ...celda, textAlign: "right" }}>{p.stock_fisico}</td>
                  <td style={celda}>{p.precio ? importe(p.precio) : "—"}</td>
                  <td style={{ ...celda, textAlign: "center" }}>
                    <TextoVigente activo={p.activo} />
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <AccionesCatalogo
                      actorId={actor.id}
                      fila={{ segmento: "supplies", codigo: p.id, nombre: p.nombre, activo: p.activo }}
                      permitidas={permitidas}
                      editable={datos.editable}
                      ocupado={ocupado}
                      onEditar={() => editar(p)}
                      onVigencia={async (activo) =>
                        guardado(
                          await put<Guardado>(`/api/admin/products/${encodeURIComponent(p.id)}`, {
                            ...cuerpoProducto(datosDeProducto(p), actor.id, p, editaPrecio),
                            activo,
                          }),
                          `Se guardó el producto ${p.id}.`,
                        )
                      }
                      onEliminado={(codigo) => {
                        setDatos((actual) => actual && { ...actual, productos: actual.productos.filter((x) => x.id !== codigo) });
                        setAviso(`Se eliminó el producto ${codigo}.`);
                      }}
                      ejecutar={ejecutar}
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {ventana && (
        <FormularioModal
          titulo={ventana.producto ? `Editar producto ${ventana.producto.id}` : "Nuevo producto"}
          textoConfirmar={ventana.producto ? "Guardar cambios" : "Crear producto"}
          listo={listo}
          amplio
          onCerrar={() => setVentana(null)}
          onConfirmar={async () => {
            const { producto, datos: d } = ventana;
            const cuerpo = cuerpoProducto(d, actor.id, producto, editaPrecio);
            const resultado = producto
              ? await put<Guardado>(`/api/admin/products/${encodeURIComponent(producto.id)}`, cuerpo)
              : await post<Guardado>("/api/admin/products", cuerpo);
            guardado(
              resultado,
              producto
                ? `Se guardó el producto ${resultado.producto.id}.`
                : `Se creó ${resultado.producto.id} ${resultado.producto.nombre}.`,
            );
          }}
        >
          <FormularioProducto
            datos={ventana.datos}
            anterior={ventana.producto}
            clasificacion={clasificacion}
            editaPrecio={editaPrecio}
            problema={problema}
            errorMinimo={minimo.error}
            onCambiar={cambiar}
            onClase={(clase) => setVentana({ ...ventana, datos: conClase(ventana.datos, clase, clasificacion) })}
          />
        </FormularioModal>
      )}
    </section>
  );
}

function TextoEquipo({ producto, clasificacion }: { producto: Producto; clasificacion: ClasificacionInsumos }) {
  if (producto.clase !== "REPUESTO") return <span style={{ color: colores.suave }}>No aplica</span>;
  const modelos = producto.modelos_compatibles.map((m) => nombreModeloClasificacion(m, clasificacion));
  const texto = modelos.length
    ? modelos.join(", ")
    : producto.marca_equipo
      ? `Todos los ${producto.marca_equipo}`
      : "Universal";
  return (
    <span title={producto.modelos_compatibles.join(", ")}>
      {texto}
      {producto.modelos_pendientes.length > 0 && (
        <span style={{ display: "block", fontSize: "0.75rem", color: colores.alerta }}>
          {producto.modelos_pendientes.length} pendiente(s) de aprobación
        </span>
      )}
    </span>
  );
}

function FiltrosProductos({
  filtro,
  onCambiar,
  clasificacion,
}: {
  filtro: FiltroProductos;
  onCambiar: (filtro: FiltroProductos) => void;
  clasificacion: ClasificacionInsumos;
}) {
  const categorias = filtro.clase
    ? categoriasDeClase(clasificacion, filtro.clase)
    : opcionesCategoria(clasificacion);
  const filtroCampo = { flex: "1 1 150px", minWidth: 0 } as const;
  return (
    <div role="search" aria-label="Filtros de productos" style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
      <label style={{ ...filtroCampo, flex: "2 1 220px" }}>
        <span style={{ display: "block", fontSize: "0.75rem", color: colores.suave }}>Buscar</span>
        <input
          value={filtro.texto ?? ""}
          placeholder="Código, nombre, característica…"
          onChange={(e) => onCambiar({ ...filtro, texto: e.target.value })}
          style={estiloInput}
        />
      </label>
      <label style={filtroCampo}>
        <span style={{ display: "block", fontSize: "0.75rem", color: colores.suave }}>Clase</span>
        <select
          value={filtro.clase ?? ""}
          onChange={(e) => onCambiar({ ...filtro, clase: e.target.value as ClaseProducto | "", categoria: "" })}
          style={estiloInput}
        >
          <option value="">Todas</option>
          {CLASES.map((c) => (
            <option key={c} value={c}>
              {NOMBRE_CLASE[c]}
            </option>
          ))}
        </select>
      </label>
      <label style={filtroCampo}>
        <span style={{ display: "block", fontSize: "0.75rem", color: colores.suave }}>Categoría</span>
        <select value={filtro.categoria ?? ""} onChange={(e) => onCambiar({ ...filtro, categoria: e.target.value })} style={estiloInput}>
          <option value="">Todas</option>
          {categorias.map((c) => (
            <option key={c.id} value={c.id}>
              {c.etiqueta}
            </option>
          ))}
        </select>
      </label>
      <label style={filtroCampo}>
        <span style={{ display: "block", fontSize: "0.75rem", color: colores.suave }}>Marca</span>
        <select value={filtro.fabricante ?? ""} onChange={(e) => onCambiar({ ...filtro, fabricante: e.target.value })} style={estiloInput}>
          <option value="">Todas</option>
          {clasificacion.fabricantes.map((f) => (
            <option key={f.id} value={f.id}>
              {f.nombre}
            </option>
          ))}
        </select>
      </label>
      <label style={filtroCampo}>
        <span style={{ display: "block", fontSize: "0.75rem", color: colores.suave }}>Modelo</span>
        <select value={filtro.modelo ?? ""} onChange={(e) => onCambiar({ ...filtro, modelo: e.target.value })} style={estiloInput}>
          <option value="">Todos</option>
          {clasificacion.modelos.map((m) => (
            <option key={m.id} value={m.id}>
              {m.nombre}
            </option>
          ))}
        </select>
      </label>
      <label style={{ display: "flex", gap: "0.3rem", alignItems: "center", fontSize: "0.85rem" }}>
        <input
          type="checkbox"
          checked={filtro.soloVigentes ?? false}
          onChange={(e) => onCambiar({ ...filtro, soloVigentes: e.target.checked })}
        />
        Solo vigentes
      </label>
    </div>
  );
}

function FormularioProducto({
  datos,
  anterior,
  clasificacion,
  editaPrecio,
  problema,
  errorMinimo,
  onCambiar,
  onClase,
}: {
  datos: DatosProducto;
  anterior: Producto | null;
  clasificacion: ClasificacionInsumos;
  editaPrecio: boolean;
  problema: string | null;
  errorMinimo: string | null;
  onCambiar: (cambios: Partial<DatosProducto>) => void;
  onClase: (clase: ClaseProducto) => void;
}) {
  const categorias = categoriasDeClase(clasificacion, datos.clase, anterior?.categoria_id ?? null);
  const fabricantes = clasificacion.fabricantes.filter((f) => f.activo || f.id === anterior?.fabricante_id);
  const marcas = [...new Set(clasificacion.modelos.map((m) => m.marca))].sort();
  const aviso = avisoCambioDeClase(anterior, datos);
  const grilla = { display: "grid", gap: "0 0.6rem", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" } as const;
  return (
    <>
      <fieldset style={{ border: "none", padding: 0, margin: "0 0 0.6rem" }}>
        <legend style={{ fontSize: "0.85rem", fontWeight: 600 }}>Clase</legend>
        <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap", fontSize: "0.9rem" }}>
          {CLASES.map((c) => (
            <label key={c} style={{ display: "flex", gap: "0.3rem", alignItems: "center" }}>
              <input type="radio" name="clase" checked={datos.clase === c} onChange={() => onClase(c)} />
              {NOMBRE_CLASE[c]}
            </label>
          ))}
        </div>
        <p style={{ margin: "0.2rem 0 0", fontSize: "0.8rem", color: colores.suave }}>{REGLA_CLASE[datos.clase]}</p>
      </fieldset>
      {aviso && (
        <p role="note" style={{ margin: "0 0 0.6rem", fontSize: "0.8rem", color: colores.alerta }}>
          {aviso}
        </p>
      )}
      <div style={grilla}>
        <Campo etiqueta="Nombre">
          <input value={datos.nombre} onChange={(e) => onCambiar({ nombre: e.target.value })} style={estiloInput} />
        </Campo>
        <Campo etiqueta={`Categoría de ${NOMBRE_CLASE[datos.clase]}`}>
          <select value={datos.categoria_id} onChange={(e) => onCambiar({ categoria_id: e.target.value })} style={estiloInput}>
            <option value="">Elegí una categoría</option>
            {categorias.map((c) => (
              <option key={c.id} value={c.id}>
                {c.etiqueta}
                {c.activo ? "" : " (de baja)"}
              </option>
            ))}
          </select>
        </Campo>
        <Campo etiqueta="Marca fabricante (opcional)">
          <select value={datos.fabricante_id} onChange={(e) => onCambiar({ fabricante_id: e.target.value })} style={estiloInput}>
            <option value="">Sin marca</option>
            {fabricantes.map((f) => (
              <option key={f.id} value={f.id}>
                {f.nombre}
                {f.activo ? "" : " (de baja)"}
              </option>
            ))}
          </select>
        </Campo>
        <Campo etiqueta="Características (opcional)">
          <input
            value={datos.caracteristicas}
            placeholder="Con marco, OLED, 3110 mAh…"
            onChange={(e) => onCambiar({ caracteristicas: e.target.value })}
            style={estiloInput}
          />
        </Campo>
        <Campo etiqueta="Unidad de medida">
          <input value={datos.unidad} placeholder="unidad, ml, g…" onChange={(e) => onCambiar({ unidad: e.target.value })} style={estiloInput} />
        </Campo>
        <label style={{ display: "flex", gap: "0.3rem", alignItems: "center", fontSize: "0.9rem", marginTop: "1.2rem" }}>
          <input type="checkbox" checked={datos.activo} onChange={(e) => onCambiar({ activo: e.target.checked })} />
          Vigente
        </label>
      </div>
      {categorias.length === 0 && (
        <p style={{ margin: "0 0 0.6rem", fontSize: "0.8rem", color: colores.alerta }}>
          No hay categorías de {NOMBRE_CLASE[datos.clase]}: se dan de alta en «Categorías de productos».
        </p>
      )}
      {datos.clase === "REPUESTO" && (
        <fieldset style={{ border: `1px solid ${colores.borde}`, borderRadius: 6, padding: "0.6rem", margin: "0 0 0.6rem" }}>
          <legend style={{ fontSize: "0.85rem" }}>Compatibilidad con equipos</legend>
          <Campo etiqueta="Marca del equipo (opcional; sin modelos sirve para todos los de esa marca)">
            <input
              list="marcas-equipo"
              value={datos.marca_equipo}
              placeholder="Apple, Samsung, Motorola…"
              onChange={(e) => onCambiar({ marca_equipo: e.target.value })}
              style={estiloInput}
            />
            <datalist id="marcas-equipo">
              {marcas.map((m) => (
                <option key={m} value={m} />
              ))}
            </datalist>
          </Campo>
          <p style={{ margin: "0.4rem 0 0.2rem", fontSize: "0.85rem", fontWeight: 600 }}>Modelos compatibles (aprobados)</p>
          <SelectorModelos
            seleccionados={datos.modelos_compatibles}
            previos={anterior?.modelos_compatibles ?? []}
            clasificacion={clasificacion}
            onCambiar={(modelos) => onCambiar({ modelos_compatibles: modelos })}
            textoUniversal={datos.marca_equipo.trim() ? `Todos los modelos ${datos.marca_equipo.trim()}` : undefined}
          />
          <p style={{ margin: "0.6rem 0 0.2rem", fontSize: "0.85rem", fontWeight: 600 }}>
            Pendientes de aprobación (se conservan; no se ofrecen como pieza)
          </p>
          <SelectorModelos
            seleccionados={datos.modelos_pendientes}
            previos={anterior?.modelos_pendientes ?? []}
            clasificacion={clasificacion}
            onCambiar={(modelos) => onCambiar({ modelos_pendientes: modelos })}
            textoUniversal="Ninguna pendiente"
            textoRestringido="Hay compatibilidades a revisar"
            avisoVacio="Elegí los modelos a revisar."
          />
        </fieldset>
      )}
      <fieldset style={{ border: `1px solid ${colores.borde}`, borderRadius: 6, padding: "0.6rem", margin: "0 0 0.6rem" }}>
        <legend style={{ fontSize: "0.85rem" }}>Stock y precio</legend>
        <div style={grilla}>
          <Campo etiqueta="Control">
            <select value={datos.control} onChange={(e) => onCambiar({ control: e.target.value as ControlInsumo })} style={estiloInput}>
              {(Object.keys(NOMBRE_CONTROL) as ControlInsumo[]).map((c) => (
                <option key={c} value={c}>
                  {NOMBRE_CONTROL[c]}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Stock mínimo (opcional)">
            <input
              inputMode="decimal"
              value={datos.stock_minimo}
              placeholder="Sin mínimo"
              aria-invalid={errorMinimo !== null}
              onChange={(e) => onCambiar({ stock_minimo: e.target.value })}
              style={estiloInput}
            />
          </Campo>
          <Campo etiqueta={editaPrecio ? "Precio (opcional)" : "Precio (lo cambia quien gestiona precios)"}>
            <input
              inputMode="decimal"
              value={datos.precio}
              readOnly={!editaPrecio}
              aria-readonly={!editaPrecio}
              onChange={(e) => onCambiar({ precio: e.target.value })}
              style={{ ...estiloInput, background: editaPrecio ? "#fff" : colores.fondo }}
            />
          </Campo>
        </div>
        {errorMinimo && <p style={{ margin: 0, fontSize: "0.8rem", color: colores.error }}>{errorMinimo}</p>}
      </fieldset>
      {problema && (
        <p role="alert" style={{ margin: "0 0 0.4rem", fontSize: "0.8rem", color: colores.error }}>
          {problema}
        </p>
      )}
      {!anterior && (
        <p style={{ margin: 0, fontSize: "0.8rem", color: colores.suave }}>
          El código se asigna al guardar y un producto nuevo empieza sin stock.
        </p>
      )}
    </>
  );
}
