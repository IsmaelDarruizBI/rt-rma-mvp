/**
 * Categorías de insumos y marcas de repuestos (DEC-AJ-14; VAL-11).
 *
 * - Categorías de dos niveles: una categoría («Baterías», «Módulos») y sus
 *   subcategorías («Módulos › OLED»), en una vista jerárquica: cada
 *   categoría se abre o se cierra para ver sus subcategorías. El nivel y la
 *   categoría se eligen en el alta y no cambian.
 * - Marcas (antes «Fabricantes de repuestos»; en la API sigue siendo la
 *   entidad `fabricante`): la marca del repuesto, distinta de la del
 *   equipo. No cambia el Tipo de Reparación ni el precio de venta.
 * - Alta y edición en una ventana, sin campos de código (CAT-NNN y FAB-NNN
 *   los asigna la API).
 * - VAL-11: cada operación con su permiso (CATEGORIA_INSUMO_* y MARCA_*).
 *   Eliminar solo sin relaciones ni historial (una categoría con
 *   subcategorías o insumos no se elimina): si no, se desactiva y los
 *   insumos que ya la tienen la conservan. En el modo JSON, de solo lectura.
 */

import { useCallback, useEffect, useState } from "react";

import * as api from "../../api/clasificacionInsumos";
import type { ClasificacionAdmin } from "../../api/clasificacionInsumos";
import {
  EncabezadoListado,
  FormularioModal,
  Mensajes,
  mensajeDe,
  useComando,
} from "../../components/FormularioModal";
import { Boton, Campo, colores, estiloInput } from "../../components/ui";
import type { Usuario } from "../../types/api";
import {
  type CategoriaInsumo,
  type FabricanteRepuesto,
  alternarAbierta,
  arbolCategorias,
  nombreRepetido,
} from "../inventario/clasificacion";
import { AccionesCatalogo, TextoVigente } from "./EliminarCatalogo";
import { operacionesPermitidas } from "./catalogos";
import { CLASES, type ClaseProducto, NOMBRE_CLASE } from "./catalogoProductos";
import { conElemento } from "./listados";

function useClasificacionAdmin() {
  const [datos, setDatos] = useState<ClasificacionAdmin | null>(null);
  const comando = useComando();
  const { setError } = comando;
  const cargar = useCallback(() => {
    api
      .obtenerClasificacionAdmin()
      .then(setDatos)
      .catch((causa: unknown) => setError(mensajeDe(causa)));
  }, [setError]);
  useEffect(cargar, [cargar]);
  return { datos, setDatos, ...comando };
}

const celda = { padding: "0.25rem 0.5rem" } as const;

// --- Categorías ----------------------------------------------------------------

interface EdicionCategoria {
  categoria: CategoriaInsumo | null;
  nombre: string;
  /** En un alta: la categoría de la subcategoría ("" = primer nivel). */
  padre: string;
  /** DEC-AJ-51: la Clase, en el alta de una categoría (fija después). */
  clase: ClaseProducto;
}

export function CategoriasInsumoAdmin({ actor }: { actor: Usuario }) {
  const { datos, setDatos, error, setError, aviso, setAviso, ocupado, ejecutar } =
    useClasificacionAdmin();
  const [ventana, setVentana] = useState<EdicionCategoria | null>(null);
  const [resaltado, setResaltado] = useState<string | null>(null);
  const [abiertas, setAbiertas] = useState<Set<string>>(() => new Set());
  const permitidas = operacionesPermitidas(actor, "CATEGORIA_INSUMO");

  if (!datos) return <Mensajes error={error} aviso={aviso} />;
  const editable = datos.editable;

  const guardada = (categoria: CategoriaInsumo, texto: string) => {
    setDatos((actual) =>
      actual && { ...actual, categorias: conElemento(actual.categorias, categoria, (c) => c.id) },
    );
    // Una subcategoría nueva o editada se ve: su categoría queda abierta.
    if (categoria.padre_id) setAbiertas((actuales) => new Set(actuales).add(categoria.padre_id!));
    setResaltado(categoria.id);
    setError(null);
    setAviso(texto);
  };
  const eliminada = (codigo: string) => {
    setDatos((actual) => actual && { ...actual, categorias: actual.categorias.filter((c) => c.id !== codigo) });
    setError(null);
    setAviso(`Se eliminó ${codigo}.`);
  };
  const vigencia = (categoria: CategoriaInsumo) => async (activo: boolean) =>
    guardada(
      await api.editarCategoria(actor.id, categoria.id, { nombre: categoria.nombre, activo }),
      `Se guardó ${categoria.id}.`,
    );

  const arbol = arbolCategorias(datos.categorias);
  const pares = ventana
    ? datos.categorias.filter(
        (c) =>
          c.padre_id === (ventana.categoria ? ventana.categoria.padre_id : ventana.padre || null) &&
          (c.clase ?? "REPUESTO") === (ventana.categoria?.clase ?? claseDeAlta(ventana)),
      )
    : [];
  function claseDeAlta(v: EdicionCategoria): ClaseProducto {
    // Una subcategoría tiene la Clase de su categoría.
    const padre = datos?.categorias.find((c) => c.id === v.padre);
    return padre ? ((padre.clase as ClaseProducto | undefined) ?? "REPUESTO") : v.clase;
  }
  const repetida = ventana && nombreRepetido(pares, ventana.nombre, ventana.categoria?.id);
  const listo = ventana !== null && ventana.nombre.trim() !== "" && !repetida;
  const nombrePadre = (id: string) => datos.categorias.find((c) => c.id === id)?.nombre ?? id;
  const puedeCrear = editable && permitidas.crear;

  const fila = (categoria: CategoriaInsumo) => ({
    segmento: "supply-categories" as const,
    codigo: categoria.id,
    nombre: categoria.nombre,
    activo: categoria.activo,
  });

  return (
    <section>
      <EncabezadoListado
        titulo="Categorías de insumos"
        nuevo={puedeCrear ? "Nueva categoría" : undefined}
        onNuevo={() => setVentana({ categoria: null, nombre: "", padre: "", clase: "REPUESTO" })}
      >
        {arbol.some((n) => n.subcategorias.length > 0) && (
          <>
            <Boton
              variante="secundario"
              onClick={() => setAbiertas(new Set(arbol.map((n) => n.categoria.id)))}
            >
              Abrir todas
            </Boton>
            <Boton variante="secundario" onClick={() => setAbiertas(new Set())}>
              Cerrar todas
            </Boton>
          </>
        )}
      </EncabezadoListado>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
        Dos niveles: categoría (por ejemplo «Baterías» o «Módulos») y subcategoría («Módulos ›
        OLED»). Cada insumo sigue siendo un repuesto con su propio stock; la clasificación sirve
        para buscar, filtrar y elegir piezas. Una categoría con subcategorías, insumos o historial
        no se elimina: se desactiva y los insumos que la tienen la conservan.
        {!editable && " En este entorno (modo JSON) es de solo lectura."}
      </p>
      <Mensajes error={error} aviso={aviso} />
      {arbol.length === 0 ? (
        <p style={{ fontSize: "0.85rem", color: colores.suave }}>Todavía no hay categorías.</p>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "0.5rem" }}>
          {arbol.map(({ categoria, subcategorias }) => {
            const abierta = abiertas.has(categoria.id);
            const idLista = `subcategorias-${categoria.id}`;
            return (
              <li
                key={categoria.id}
                style={{
                  border: `1px solid ${colores.borde}`,
                  borderRadius: 6,
                  padding: "0.4rem 0.6rem",
                  background: resaltado === categoria.id ? "#eff6ff" : undefined,
                  fontSize: "0.85rem",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    gap: "0.5rem",
                    alignItems: "center",
                    justifyContent: "space-between",
                    flexWrap: "wrap",
                  }}
                >
                  <button
                    type="button"
                    aria-expanded={abierta}
                    aria-controls={idLista}
                    onClick={() => setAbiertas(alternarAbierta(abiertas, categoria.id))}
                    style={{
                      display: "flex",
                      gap: "0.4rem",
                      alignItems: "center",
                      background: "none",
                      border: 0,
                      padding: "0.2rem 0",
                      cursor: "pointer",
                      font: "inherit",
                      color: colores.texto,
                      textAlign: "left",
                    }}
                  >
                    <span aria-hidden="true" style={{ width: "1em", color: colores.suave }}>
                      {abierta ? "▾" : "▸"}
                    </span>
                    <strong>{categoria.nombre}</strong>
                    <span style={{ color: colores.suave }}>
                      {NOMBRE_CLASE[(categoria.clase as ClaseProducto | undefined) ?? "REPUESTO"]} ·
                    </span>
                    <span style={{ color: colores.suave }}>
                      {categoria.id} · {subcategorias.length}{" "}
                      {subcategorias.length === 1 ? "subcategoría" : "subcategorías"}
                    </span>
                    {!categoria.activo && <span style={{ color: colores.alerta }}>· no vigente</span>}
                  </button>
                  <AccionesCatalogo
                    actorId={actor.id}
                    fila={fila(categoria)}
                    permitidas={permitidas}
                    editable={editable}
                    ocupado={ocupado}
                    onEditar={() => setVentana({ categoria, nombre: categoria.nombre, padre: "", clase: "REPUESTO" })}
                    onVigencia={vigencia(categoria)}
                    onEliminado={eliminada}
                    ejecutar={ejecutar}
                  >
                    {puedeCrear && categoria.activo && (
                      <Boton
                        variante="secundario"
                        disabled={ocupado}
                        onClick={() => setVentana({ categoria: null, nombre: "", padre: categoria.id, clase: "REPUESTO" })}
                      >
                        + Subcategoría
                      </Boton>
                    )}
                  </AccionesCatalogo>
                </div>
                {abierta && (
                  <div id={idLista} style={{ margin: "0.3rem 0 0 1.4rem" }}>
                    {subcategorias.length === 0 ? (
                      <p style={{ margin: "0.2rem 0", color: colores.suave }}>Sin subcategorías.</p>
                    ) : (
                      <div style={{ overflowX: "auto" }}>
                        <table style={{ borderCollapse: "collapse", minWidth: 380 }}>
                          <thead>
                            <tr>
                              {["Código", "Subcategoría", "Vigente", ""].map((t) => (
                                <th key={t} style={{ ...celda, textAlign: "left" }}>
                                  {t}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {subcategorias.map((sub) => (
                              <tr
                                key={sub.id}
                                style={{ background: resaltado === sub.id ? "#eff6ff" : undefined }}
                              >
                                <td style={celda}>{sub.id}</td>
                                <td style={celda}>
                                  {sub.nombre}
                                  {sub.activo && !categoria.activo && (
                                    <span style={{ color: colores.suave }}> (su categoría está de baja)</span>
                                  )}
                                </td>
                                <td style={celda}>
                                  <TextoVigente activo={sub.activo} />
                                </td>
                                <td style={celda}>
                                  <AccionesCatalogo
                                    actorId={actor.id}
                                    fila={fila(sub)}
                                    permitidas={permitidas}
                                    editable={editable}
                                    ocupado={ocupado}
                                    onEditar={() => setVentana({ categoria: sub, nombre: sub.nombre, padre: "", clase: "REPUESTO" })}
                                    onVigencia={vigencia(sub)}
                                    onEliminado={eliminada}
                                    ejecutar={ejecutar}
                                  />
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {ventana && (
        <FormularioModal
          titulo={
            ventana.categoria
              ? `Editar ${ventana.categoria.id}`
              : ventana.padre
                ? `Nueva subcategoría de ${nombrePadre(ventana.padre)}`
                : "Nueva categoría"
          }
          textoConfirmar={ventana.categoria ? "Guardar" : "Crear"}
          listo={listo}
          onCerrar={() => setVentana(null)}
          onConfirmar={async () => {
            const resultado = ventana.categoria
              ? await api.editarCategoria(actor.id, ventana.categoria.id, {
                  nombre: ventana.nombre.trim(),
                  activo: ventana.categoria.activo,
                })
              : await api.crearCategoria(actor.id, {
                  nombre: ventana.nombre.trim(),
                  padre_id: ventana.padre || null,
                  activo: true,
                  clase: claseDeAlta(ventana),
                });
            guardada(
              resultado,
              ventana.categoria ? `Se guardó ${resultado.id}.` : `Se creó ${resultado.id} ${resultado.nombre}.`,
            );
          }}
        >
          {!ventana.categoria && !ventana.padre && (
            <Campo etiqueta="Clase (fija después del alta)">
              <select
                value={ventana.clase}
                onChange={(e) => setVentana({ ...ventana, clase: e.target.value as ClaseProducto })}
                style={estiloInput}
              >
                {CLASES.map((c) => (
                  <option key={c} value={c}>
                    {NOMBRE_CLASE[c]}
                  </option>
                ))}
              </select>
            </Campo>
          )}
          <Campo etiqueta="Nombre">
            <input
              value={ventana.nombre}
              onChange={(e) => setVentana({ ...ventana, nombre: e.target.value })}
              placeholder={ventana.padre || ventana.categoria?.padre_id ? "OLED" : "Baterías"}
              style={estiloInput}
            />
          </Campo>
          <p style={{ margin: "0 0 0.6rem", fontSize: "0.8rem", color: repetida ? colores.error : colores.suave }}>
            {repetida
              ? `Ya existe ${repetida.id} «${repetida.nombre}» en el mismo nivel.`
              : ventana.categoria
                ? "El código, el nivel y la categoría no cambian."
                : "El código se asigna al guardar."}
          </p>
        </FormularioModal>
      )}
    </section>
  );
}

// --- Marcas (la entidad «fabricante» de la API) ----------------------------------

export function FabricantesRepuestoAdmin({ actor }: { actor: Usuario }) {
  const { datos, setDatos, error, setError, aviso, setAviso, ocupado, ejecutar } =
    useClasificacionAdmin();
  const [ventana, setVentana] = useState<{ fabricante: FabricanteRepuesto | null; nombre: string } | null>(
    null,
  );
  const [resaltado, setResaltado] = useState<string | null>(null);
  const permitidas = operacionesPermitidas(actor, "MARCA");

  if (!datos) return <Mensajes error={error} aviso={aviso} />;
  const editable = datos.editable;

  const guardado = (fabricante: FabricanteRepuesto, texto: string) => {
    setDatos((actual) =>
      actual && { ...actual, fabricantes: conElemento(actual.fabricantes, fabricante, (f) => f.id) },
    );
    setResaltado(fabricante.id);
    setError(null);
    setAviso(texto);
  };
  const eliminado = (codigo: string) => {
    setDatos((actual) => actual && { ...actual, fabricantes: actual.fabricantes.filter((f) => f.id !== codigo) });
    setError(null);
    setAviso(`Se eliminó ${codigo}.`);
  };
  const repetido = ventana && nombreRepetido(datos.fabricantes, ventana.nombre, ventana.fabricante?.id);
  const listo = ventana !== null && ventana.nombre.trim() !== "" && !repetido;

  return (
    <section>
      <EncabezadoListado
        titulo="Marcas"
        nuevo={editable && permitidas.crear ? "Nueva marca" : undefined}
        onNuevo={() => setVentana({ fabricante: null, nombre: "" })}
      />
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
        La marca del repuesto, distinta de la marca del equipo. No cambia el Tipo de Reparación ni
        el precio de venta: el costo es de cada insumo. Una marca con insumos o historial no se
        elimina: se desactiva.
        {!editable && " En este entorno (modo JSON) es de solo lectura."}
      </p>
      <Mensajes error={error} aviso={aviso} />
      {datos.fabricantes.length === 0 ? (
        <p style={{ fontSize: "0.85rem", color: colores.suave }}>Todavía no hay marcas.</p>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse", fontSize: "0.85rem", minWidth: 380 }}>
            <thead>
              <tr>
                {["Código", "Marca", "Vigente", ""].map((t) => (
                  <th key={t} style={{ ...celda, textAlign: "left" }}>
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {datos.fabricantes.map((fabricante) => (
                <tr key={fabricante.id} style={{ background: resaltado === fabricante.id ? "#eff6ff" : undefined }}>
                  <td style={celda}>{fabricante.id}</td>
                  <td style={celda}>{fabricante.nombre}</td>
                  <td style={celda}>
                    <TextoVigente activo={fabricante.activo} />
                  </td>
                  <td style={celda}>
                    <AccionesCatalogo
                      actorId={actor.id}
                      fila={{
                        segmento: "supply-manufacturers",
                        codigo: fabricante.id,
                        nombre: fabricante.nombre,
                        activo: fabricante.activo,
                      }}
                      permitidas={permitidas}
                      editable={editable}
                      ocupado={ocupado}
                      onEditar={() => setVentana({ fabricante, nombre: fabricante.nombre })}
                      onVigencia={async (activo) =>
                        guardado(
                          await api.editarFabricante(actor.id, fabricante.id, { nombre: fabricante.nombre, activo }),
                          `Se guardó ${fabricante.id}.`,
                        )
                      }
                      onEliminado={eliminado}
                      ejecutar={ejecutar}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {ventana && (
        <FormularioModal
          titulo={ventana.fabricante ? `Editar ${ventana.fabricante.id}` : "Nueva marca"}
          textoConfirmar={ventana.fabricante ? "Guardar" : "Crear marca"}
          listo={listo}
          onCerrar={() => setVentana(null)}
          onConfirmar={async () => {
            const datosMarca = {
              nombre: ventana.nombre.trim(),
              activo: ventana.fabricante?.activo ?? true,
            };
            const resultado = ventana.fabricante
              ? await api.editarFabricante(actor.id, ventana.fabricante.id, datosMarca)
              : await api.crearFabricante(actor.id, datosMarca);
            guardado(
              resultado,
              ventana.fabricante ? `Se guardó ${resultado.id}.` : `Se creó ${resultado.id} ${resultado.nombre}.`,
            );
          }}
        >
          <Campo etiqueta="Nombre">
            <input
              value={ventana.nombre}
              onChange={(e) => setVentana({ ...ventana, nombre: e.target.value })}
              style={estiloInput}
            />
          </Campo>
          <p style={{ margin: "0 0 0.6rem", fontSize: "0.8rem", color: repetido ? colores.error : colores.suave }}>
            {repetido
              ? `Ya existe ${repetido.id} «${repetido.nombre}».`
              : ventana.fabricante
                ? "El código no cambia."
                : "El código se asigna al guardar."}
          </p>
        </FormularioModal>
      )}
    </section>
  );
}
