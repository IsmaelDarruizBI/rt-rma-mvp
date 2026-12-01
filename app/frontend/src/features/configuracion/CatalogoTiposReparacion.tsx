/**
 * Configuración › Tipos de reparación por Tipo de nivel 1 (DEC-AJ-34).
 *
 * Tabla: código, Tipo, variantes, modelos compatibles, precio (configurado,
 * parcial o pendiente sobre los modelos compatibles), estado y acciones,
 * con búsqueda y filtros. El detalle de un Tipo se organiza en secciones:
 * información general, variantes, modelos compatibles, precios, insumos
 * necesarios, Mesas, puntajes y garantías. Cada variante es un Tipo +
 * Variante (TR-…): precios, insumos, Mesas, puntaje y garantías son suyos.
 *
 * Reutiliza los editores existentes (precios por modelo, insumos
 * necesarios y los campos del Tipo); el motor de reservas no cambia. Cada
 * operación exige su permiso y el backend lo valida igual.
 */

import { useEffect, useMemo, useState } from "react";

import * as api from "../../api/configuracion";
import type {
  CatalogoConfigurable,
  CatalogoReparaciones,
  DatosClase,
  InsumosNecesariosAdmin,
  ModeloAdmin,
} from "../../api/configuracion";
import { FormularioModal, Mensajes, useComando } from "../../components/FormularioModal";
import { Boton, Campo, colores, estiloInput, importe } from "../../components/ui";
import { puede } from "../../lib/roles";
import type { ClaseReparacion, TipoReparacion, Usuario } from "../../types/api";
import {
  cambiosDeCompatibilidad,
  compatibilidadesDe,
  type FilaTipo,
  filasDelCatalogo,
  filtrarFilas,
  type FiltroTipos,
  modelosDeLaVariante,
  precioDeVariante,
  SIN_FILTRO,
  TEXTO_ORIGEN,
  TEXTO_PRECIO,
  tiposDeMesaCon,
  variantesParaAgregar,
} from "./catalogoReparaciones";
import { operacionesPermitidas } from "./catalogos";
import { conInsumosDelTipo, resumenInsumosNecesarios } from "./insumosNecesarios";
import { conElemento } from "./listados";
import { TextoVigente } from "./EliminarCatalogo";
import { VentanaInsumosNecesarios } from "./VentanaInsumosNecesarios";
import { datosDe, PreciosPorModelo } from "./TiposReparacion";
import { tiposExistentes } from "./tiposHeredados";

const SOLO_ADMINISTRACION = ["ADMINISTRADOR"];
const celda = { padding: "0.25rem 0.5rem", verticalAlign: "top" as const };
const nota = { margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave };

function Seccion({ numero, titulo, children }: { numero: number; titulo: string; children: React.ReactNode }) {
  return (
    <section
      aria-label={titulo}
      style={{ margin: "0 0 1rem", padding: "0.5rem 0.7rem", border: `1px solid ${colores.borde}`, borderRadius: 6 }}
    >
      <h4 style={{ margin: "0 0 0.4rem" }}>
        {numero}. {titulo}
      </h4>
      {children}
    </section>
  );
}

function textoPrecio(tipo: TipoReparacion): string {
  if (!tipo.precio_por_modelo) return `Precio único ${importe(String(tipo.precio))}`;
  const p = precioDeVariante(tipo);
  return `${TEXTO_PRECIO[p.estado]}: ${p.conPrecio} de ${p.compatibles} modelos con precio`;
}

export function CatalogoTiposReparacion({
  actor,
  catalogo,
  necesarios,
  onTipo,
  onMesa,
  onNecesarios,
  onCambio,
}: {
  actor: Usuario;
  catalogo: CatalogoConfigurable;
  necesarios: InsumosNecesariosAdmin | null;
  /** Un Tipo + Variante cambió (o se creó). */
  onTipo: (tipo: TipoReparacion) => void;
  onMesa: (mesaId: string, tipos: string[]) => void;
  onNecesarios: (datos: InsumosNecesariosAdmin) => void;
  onCambio?: () => void;
}) {
  const [reparaciones, setReparaciones] = useState<CatalogoReparaciones | null>(null);
  const [modelos, setModelos] = useState<ModeloAdmin[]>([]);
  const [filtro, setFiltro] = useState<FiltroTipos>(SIN_FILTRO);
  const [abierta, setAbierta] = useState<string | null>(null);
  const [alta, setAlta] = useState<DatosClase | null>(null);
  const { error, setError, aviso, setAviso } = useComando();
  const permitidas = operacionesPermitidas(actor, "TIPO_REPARACION");

  useEffect(() => {
    api
      .obtenerCatalogoReparaciones()
      .then(setReparaciones)
      // Sin la lectura (backend anterior o sin permiso) no hay Tipos de nivel 1.
      .catch(() => setReparaciones(api.CATALOGO_REPARACIONES_VACIO));
    api
      .obtenerModelosAdmin()
      .then((datos) => setModelos(datos.modelos))
      .catch(() => setModelos([]));
  }, []);

  const filas = useMemo(
    () =>
      reparaciones
        ? filasDelCatalogo(reparaciones.clases, catalogo.tipos, reparaciones.variantes)
        : [],
    [reparaciones, catalogo.tipos],
  );
  if (!reparaciones) return null;
  const editable = catalogo.editable && reparaciones.editable;
  const visibles = filtrarFilas(filas, filtro);

  const conClase = (clase: ClaseReparacion) =>
    setReparaciones((actual) => actual && { ...actual, clases: conElemento(actual.clases, clase, (c) => c.id) });

  const fila = filas.find((f) => f.clase.id === abierta);
  if (fila) {
    return (
      <DetalleTipo
        actor={actor}
        fila={fila}
        catalogo={catalogo}
        reparaciones={reparaciones}
        modelos={modelos}
        necesarios={necesarios}
        editable={editable}
        onVolver={() => setAbierta(null)}
        onClase={conClase}
        onTipo={(tipo) => {
          onTipo(tipo);
          onCambio?.();
        }}
        onCompatibilidades={(tipo, cambios) =>
          setReparaciones((actual) => {
            if (!actual) return actual;
            const resto = actual.compatibilidades.filter(
              (c) => !(c.tipo_reparacion_id === tipo && cambios.some((x) => x.modelo_equipo_id === c.modelo_equipo_id)),
            );
            const anteriores = compatibilidadesDe(tipo, actual.compatibilidades);
            return {
              ...actual,
              compatibilidades: [
                ...resto,
                ...cambios.map((c) => ({
                  tipo_reparacion_id: tipo,
                  modelo_equipo_id: c.modelo_equipo_id,
                  activo: c.activo,
                  origen: anteriores[c.modelo_equipo_id]?.origen ?? ("MANUAL" as const),
                })),
              ],
            };
          })
        }
        onMesa={onMesa}
        onNecesarios={onNecesarios}
      />
    );
  }

  return (
    <section style={{ marginBottom: "1.2rem" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
        <h3 style={{ margin: 0 }}>Tipos de reparación</h3>
        {editable && permitidas.crear && (
          <Boton onClick={() => setAlta({ nombre: "", descripcion: null, activo: true })}>
            Nuevo Tipo de reparación
          </Boton>
        )}
      </div>
      <p style={nota}>
        Cada Tipo se ofrece en sus variantes (Apple, Apple-express, Multimarca) y solo para los modelos
        compatibles. El precio se mide sobre esos modelos; los trabajos ya cargados conservan lo que se
        les aplicó.
      </p>
      <Mensajes error={error} aviso={aviso} />
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
        <Campo etiqueta="Buscar">
          <input
            value={filtro.texto}
            placeholder="Código o nombre"
            onChange={(e) => setFiltro({ ...filtro, texto: e.target.value })}
            style={estiloInput}
          />
        </Campo>
        <Campo etiqueta="Variante">
          <select value={filtro.variante} onChange={(e) => setFiltro({ ...filtro, variante: e.target.value })} style={estiloInput}>
            <option value="">Todas</option>
            {reparaciones.variantes.map((v) => (
              <option key={v.id} value={v.id}>
                {v.nombre}
              </option>
            ))}
          </select>
        </Campo>
        <Campo etiqueta="Precio">
          <select
            value={filtro.precio}
            onChange={(e) => setFiltro({ ...filtro, precio: e.target.value as FiltroTipos["precio"] })}
            style={estiloInput}
          >
            <option value="TODOS">Todos</option>
            {(["CONFIGURADO", "PARCIAL", "PENDIENTE", "SIN_VARIANTES"] as const).map((e) => (
              <option key={e} value={e}>
                {TEXTO_PRECIO[e]}
              </option>
            ))}
          </select>
        </Campo>
        <Campo etiqueta="Estado">
          <select
            value={filtro.estado}
            onChange={(e) => setFiltro({ ...filtro, estado: e.target.value as FiltroTipos["estado"] })}
            style={estiloInput}
          >
            <option value="TODOS">Todos</option>
            <option value="VIGENTES">Vigentes</option>
            <option value="NO_VIGENTES">No vigentes</option>
          </select>
        </Campo>
      </div>
      {filas.length === 0 ? (
        <p style={nota}>
          Todavía no hay Tipos de reparación con variantes: se cargan con el script de carga inicial o con
          «Nuevo Tipo de reparación».
        </p>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse", fontSize: "0.85rem", minWidth: 640 }}>
            <thead>
              <tr>
                {["Código", "Tipo de reparación", "Variantes", "Modelos compatibles", "Precio", "Estado", ""].map((t) => (
                  <th key={t} style={{ textAlign: "left", padding: "0.25rem 0.5rem" }}>
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visibles.map((f) => (
                <tr key={f.clase.id}>
                  <td style={celda}>{f.clase.id}</td>
                  <td style={celda}>{f.clase.nombre}</td>
                  <td style={celda}>
                    {f.variantes.length === 0 ? (
                      <span style={{ color: colores.alerta }}>Sin variantes</span>
                    ) : (
                      f.variantes.map((v) => (
                        <span key={v.tipoId} style={{ marginRight: "0.4rem", color: v.activo ? undefined : colores.suave }}>
                          {v.nombre}
                          {!v.activo && " (no vigente)"}
                        </span>
                      ))
                    )}
                  </td>
                  <td style={celda}>{f.modelosCompatibles}</td>
                  <td style={celda}>{TEXTO_PRECIO[f.precio]}</td>
                  <td style={{ ...celda, textAlign: "center" }}>
                    <TextoVigente activo={f.clase.activo} />
                  </td>
                  <td style={celda}>
                    <Boton variante="secundario" onClick={() => setAbierta(f.clase.id)}>
                      Ver detalle
                    </Boton>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {visibles.length === 0 && <p style={nota}>Ningún Tipo coincide con los filtros.</p>}
        </div>
      )}
      {alta && (
        <FormularioModal
          titulo="Nuevo Tipo de reparación"
          textoConfirmar="Crear Tipo"
          listo={alta.nombre.trim() !== ""}
          onCerrar={() => setAlta(null)}
          onConfirmar={async () => {
            const clase = await api.crearClase(actor.id, {
              ...alta,
              nombre: alta.nombre.trim(),
              descripcion: alta.descripcion?.trim() || null,
            });
            conClase(clase);
            setAlta(null);
            setError(null);
            setAviso(`Se creó ${clase.id} ${clase.nombre}. Agregale sus variantes desde el detalle.`);
            setAbierta(clase.id);
          }}
        >
          <CamposClase datos={alta} onCambio={setAlta} />
          <p style={nota}>El código se asigna al guardar. Las variantes se agregan después, en el detalle.</p>
        </FormularioModal>
      )}
    </section>
  );
}

function CamposClase({ datos, onCambio }: { datos: DatosClase; onCambio: (d: DatosClase) => void }) {
  return (
    <>
      <Campo etiqueta="Nombre">
        <input value={datos.nombre} onChange={(e) => onCambio({ ...datos, nombre: e.target.value })} style={estiloInput} />
      </Campo>
      <Campo etiqueta="Descripción (opcional)">
        <input
          value={datos.descripcion ?? ""}
          onChange={(e) => onCambio({ ...datos, descripcion: e.target.value })}
          style={estiloInput}
        />
      </Campo>
    </>
  );
}

type Edicion =
  | { que: "clase"; datos: DatosClase }
  | { que: "puntaje"; tipo: TipoReparacion; puntaje: number }
  | { que: "garantias"; tipo: TipoReparacion; con: number; sin: number };

function DetalleTipo({
  actor,
  fila,
  catalogo,
  reparaciones,
  modelos,
  necesarios,
  editable,
  onVolver,
  onClase,
  onTipo,
  onCompatibilidades,
  onMesa,
  onNecesarios,
}: {
  actor: Usuario;
  fila: FilaTipo;
  catalogo: CatalogoConfigurable;
  reparaciones: CatalogoReparaciones;
  modelos: ModeloAdmin[];
  necesarios: InsumosNecesariosAdmin | null;
  editable: boolean;
  onVolver: () => void;
  onClase: (clase: ClaseReparacion) => void;
  onTipo: (tipo: TipoReparacion) => void;
  onCompatibilidades: (tipo: string, cambios: { modelo_equipo_id: string; activo: boolean }[]) => void;
  onMesa: (mesaId: string, tipos: string[]) => void;
  onNecesarios: (datos: InsumosNecesariosAdmin) => void;
}) {
  const { error, setError, aviso, setAviso, ocupado, ejecutar } = useComando();
  const permitidas = operacionesPermitidas(actor, "TIPO_REPARACION");
  const mesasPermitidas = operacionesPermitidas(actor, "MESA");
  const editaPrecio = puede(actor, "PRECIOS_GESTIONAR", SOLO_ADMINISTRACION);
  const tipos = fila.variantes
    .map((v) => catalogo.tipos.find((t) => t.id === v.tipoId))
    .filter((t): t is TipoReparacion => t !== undefined);
  const [nuevaVariante, setNuevaVariante] = useState("");
  const [varianteModelos, setVarianteModelos] = useState(tipos[0]?.id ?? "");
  const [marcados, setMarcados] = useState<Record<string, boolean>>({});
  const [buscarModelo, setBuscarModelo] = useState("");
  const [edicion, setEdicion] = useState<Edicion | null>(null);
  const [preciosDe, setPreciosDe] = useState<TipoReparacion | null>(null);
  const [insumosDe, setInsumosDe] = useState<TipoReparacion | null>(null);
  const { clase } = fila;
  const disponibles = variantesParaAgregar(fila, reparaciones.variantes);
  const tipoModelos = tipos.find((t) => t.id === varianteModelos) ?? tipos[0];
  const actuales = tipoModelos ? compatibilidadesDe(tipoModelos.id, reparaciones.compatibilidades) : {};
  const cambios = cambiosDeCompatibilidad(actuales, marcados);
  const candidatos = tipoModelos
    ? modelosDeLaVariante(modelos, tipoModelos.alcance_marca).filter(
        (m) =>
          (m.activo || actuales[m.id]) &&
          m.nombre.toLocaleLowerCase("es").includes(buscarModelo.trim().toLocaleLowerCase("es")),
      )
    : [];
  const marcado = (modelo: string) => marcados[modelo] ?? actuales[modelo]?.activo ?? false;
  const guardarTipo = (tipo: TipoReparacion, cambio: Partial<api.DatosTipo>, texto: string) =>
    ejecutar(async () => {
      const guardado = await api.editarTipo(actor.id, tipo.id, { ...datosDe(tipo), ...cambio });
      onTipo(guardado);
      return guardado;
    }, texto);

  return (
    <section>
      <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap", marginBottom: "0.5rem" }}>
        <Boton variante="secundario" onClick={onVolver}>
          ← Volver al listado
        </Boton>
        <h3 style={{ margin: 0 }}>
          {clase.id} · {clase.nombre}
        </h3>
      </div>
      <Mensajes error={error} aviso={aviso} />

      <Seccion numero={1} titulo="Información general">
        <p style={{ margin: "0 0 0.4rem", fontSize: "0.85rem" }}>
          Código <strong>{clase.id}</strong> · {clase.descripcion ?? "Sin descripción"} ·{" "}
          <TextoVigente activo={clase.activo} />
        </p>
        {editable && (
          <div style={{ display: "flex", gap: "0.4rem" }}>
            {permitidas.editar && (
              <Boton
                variante="secundario"
                disabled={ocupado}
                onClick={() => setEdicion({ que: "clase", datos: { nombre: clase.nombre, descripcion: clase.descripcion, activo: clase.activo } })}
              >
                Editar
              </Boton>
            )}
            {permitidas.desactivar && (
              <Boton
                variante="secundario"
                disabled={ocupado}
                onClick={() =>
                  void ejecutar(async () => {
                    const guardada = await api.editarClase(actor.id, clase.id, {
                      nombre: clase.nombre,
                      descripcion: clase.descripcion,
                      activo: !clase.activo,
                    });
                    onClase(guardada);
                    return guardada;
                  }, clase.activo ? `Se desactivó ${clase.id}: sus variantes no se ofrecen.` : `Se reactivó ${clase.id}.`)
                }
              >
                {clase.activo ? "Desactivar" : "Reactivar"}
              </Boton>
            )}
          </div>
        )}
      </Seccion>

      <Seccion numero={2} titulo="Variantes">
        {tipos.length === 0 ? (
          <p style={nota}>Sin variantes: no se ofrece en las Órdenes hasta agregar al menos una.</p>
        ) : (
          <table style={{ borderCollapse: "collapse", fontSize: "0.85rem" }}>
            <tbody>
              {tipos.map((tipo) => (
                <tr key={tipo.id}>
                  <td style={celda}>{tipo.variante_nombre}</td>
                  <td style={{ ...celda, color: colores.suave }}>{tipo.id}</td>
                  <td style={celda}>
                    {tipo.compatibilidad_general === "MARCAS_NO_APPLE"
                      ? "Todos los modelos no Apple"
                      : `${(tipo.modelos_compatibles ?? []).length} modelos`}
                  </td>
                  <td style={celda}>
                    <TextoVigente activo={tipo.activo !== false} />
                  </td>
                  <td style={celda}>
                    {editable && permitidas.desactivar && (
                      <Boton
                        variante="secundario"
                        disabled={ocupado}
                        onClick={() =>
                          void guardarTipo(tipo, { activo: tipo.activo === false }, `Se guardó ${tipo.id}.`)
                        }
                      >
                        {tipo.activo === false ? "Reactivar" : "Desactivar"}
                      </Boton>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {editable && permitidas.crear && disponibles.length > 0 && (
          <div style={{ display: "flex", gap: "0.4rem", alignItems: "flex-end", marginTop: "0.4rem" }}>
            <Campo etiqueta="Agregar variante">
              <select value={nuevaVariante} onChange={(e) => setNuevaVariante(e.target.value)} style={estiloInput}>
                <option value="">Elegir…</option>
                {disponibles.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.nombre}
                  </option>
                ))}
              </select>
            </Campo>
            <div style={{ marginBottom: "0.6rem" }}>
              <Boton
                disabled={ocupado || !nuevaVariante}
                onClick={() =>
                  void ejecutar(async () => {
                    const tipo = await api.agregarVariante(actor.id, clase.id, nuevaVariante);
                    onTipo(tipo);
                    setNuevaVariante("");
                    setVarianteModelos(tipo.id);
                    return tipo;
                  }, (tipo) => `Se creó ${tipo.id} ${tipo.nombre}, con el precio pendiente y sin modelos compatibles.`)
                }
              >
                Agregar
              </Boton>
            </div>
          </div>
        )}
      </Seccion>

      <Seccion numero={3} titulo="Modelos compatibles">
        <p style={nota}>
          Qué modelos admite cada variante. Es independiente de los insumos y del stock: un trabajo puede ser
          compatible aunque no haya piezas. Un modelo excluido no se ofrece en las Órdenes nuevas; lo ya
          cargado no cambia.
        </p>
        {tipoModelos ? (
          <>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
              <Campo etiqueta="Variante">
                <select
                  value={tipoModelos.id}
                  onChange={(e) => {
                    setVarianteModelos(e.target.value);
                    setMarcados({});
                  }}
                  style={estiloInput}
                >
                  {tipos.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.variante_nombre}
                    </option>
                  ))}
                </select>
              </Campo>
              <Campo etiqueta="Buscar modelo">
                <input value={buscarModelo} onChange={(e) => setBuscarModelo(e.target.value)} style={estiloInput} />
              </Campo>
            </div>
            <div style={{ maxHeight: "40vh", overflowY: "auto" }}>
              <table style={{ borderCollapse: "collapse", fontSize: "0.85rem" }}>
                <tbody>
                  {candidatos.map((m) => (
                    <tr key={m.id}>
                      <td style={celda}>
                        <label>
                          <input
                            type="checkbox"
                            checked={marcado(m.id)}
                            disabled={!editable || !permitidas.editar || ocupado}
                            onChange={(e) => setMarcados({ ...marcados, [m.id]: e.target.checked })}
                          />{" "}
                          {m.nombre}
                          {!m.activo && " (no vigente)"}
                        </label>
                      </td>
                      <td style={{ ...celda, color: colores.suave }}>
                        {actuales[m.id] ? `${TEXTO_ORIGEN[actuales[m.id].origen]}${actuales[m.id].activo ? "" : " · excluido"}` : ""}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {editable && permitidas.editar && (
              <Boton
                disabled={ocupado || cambios.length === 0}
                onClick={() =>
                  void ejecutar(async () => {
                    const resultado = await api.guardarCompatibilidades(actor.id, tipoModelos.id, cambios);
                    onTipo(resultado.tipo);
                    onCompatibilidades(tipoModelos.id, cambios);
                    setMarcados({});
                    return resultado;
                  }, (r) => `Se guardaron ${r.cambios.length} compatibilidades de ${tipoModelos.id}.`)
                }
              >
                Guardar {cambios.length} {cambios.length === 1 ? "cambio" : "cambios"}
              </Boton>
            )}
          </>
        ) : (
          <p style={nota}>Agregá una variante para definir sus modelos.</p>
        )}
      </Seccion>

      <Seccion numero={4} titulo="Precios">
        <p style={nota}>
          Sin precio para un modelo, el trabajo lleva un precio manual autorizado o queda pendiente: no hay
          precio de respaldo.
        </p>
        <TablaPorVariante
          tipos={tipos}
          valor={textoPrecio}
          accion={(tipo) =>
            tipo.precio_por_modelo ? (
              <Boton variante="secundario" disabled={ocupado} onClick={() => setPreciosDe(tipo)}>
                {editable && editaPrecio ? "Editar precios" : "Ver precios"}
              </Boton>
            ) : null
          }
        />
      </Seccion>

      <Seccion numero={5} titulo="Repuestos necesarios">
        <p style={nota}>Una categoría de repuesto y la cantidad que necesita cada trabajo. El repuesto concreto se elige al ejecutar la reparación, según el equipo y la disponibilidad.</p>
        {necesarios ? (
          <TablaPorVariante
            tipos={tipos}
            valor={(tipo) => resumenInsumosNecesarios(necesarios, tipo.id)}
            accion={(tipo) => (
              <Boton variante="secundario" disabled={ocupado} onClick={() => setInsumosDe(tipo)}>
                {necesarios.editable && permitidas.editar ? "Editar repuestos" : "Ver repuestos"}
              </Boton>
            )}
          />
        ) : (
          <p style={nota}>No disponible en este entorno.</p>
        )}
      </Seccion>

      <Seccion numero={6} titulo="Mesas de trabajo">
        {catalogo.mesas.length === 0 ? (
          <p style={nota}>Todavía no hay Mesas.</p>
        ) : (
          <TablaPorVariante
            tipos={tipos}
            valor={(tipo) => (
              <span style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
                {catalogo.mesas.map((mesa) => (
                  <label key={mesa.id}>
                    <input
                      type="checkbox"
                      checked={mesa.tipos.includes(tipo.id)}
                      disabled={!editable || !mesasPermitidas.editar || ocupado}
                      onChange={(e) =>
                        void ejecutar(async () => {
                          // VAL-35: solo Tipos que existen (un código eliminado
                          // en otra pantalla no se vuelve a enviar).
                          const nuevos = tiposExistentes(
                            tiposDeMesaCon(mesa.tipos, tipo.id, e.target.checked),
                            catalogo.tipos,
                          );
                          const r = await api.guardarTiposDeMesa(actor.id, mesa.id, nuevos);
                          onMesa(mesa.id, nuevos);
                          return r;
                        }, `Se guardaron los tipos de ${mesa.nombre}.`)
                      }
                    />{" "}
                    {mesa.nombre}
                    {!mesa.activa && " (no vigente)"}
                  </label>
                ))}
              </span>
            )}
          />
        )}
      </Seccion>

      <Seccion numero={7} titulo="Puntajes">
        <TablaPorVariante
          tipos={tipos}
          valor={(tipo) => (tipo.puntaje === 0 ? "Sin puntaje definido" : String(tipo.puntaje))}
          accion={(tipo) =>
            editable && permitidas.editar ? (
              <Boton variante="secundario" disabled={ocupado} onClick={() => setEdicion({ que: "puntaje", tipo, puntaje: tipo.puntaje })}>
                Editar
              </Boton>
            ) : null
          }
        />
      </Seccion>

      <Seccion numero={8} titulo="Garantías">
        <TablaPorVariante
          tipos={tipos}
          valor={(tipo) => `Con check-in ${tipo.garantia_con_checkin ?? 90} días · sin check-in ${tipo.garantia_sin_checkin ?? 30} días`}
          accion={(tipo) =>
            editable && permitidas.editar ? (
              <Boton
                variante="secundario"
                disabled={ocupado}
                onClick={() =>
                  setEdicion({ que: "garantias", tipo, con: tipo.garantia_con_checkin ?? 90, sin: tipo.garantia_sin_checkin ?? 30 })
                }
              >
                Editar
              </Boton>
            ) : null
          }
        />
      </Seccion>

      {edicion?.que === "clase" && (
        <FormularioModal
          titulo={`Editar ${clase.id}`}
          textoConfirmar="Guardar"
          listo={edicion.datos.nombre.trim() !== ""}
          onCerrar={() => setEdicion(null)}
          onConfirmar={async () => {
            const guardada = await api.editarClase(actor.id, clase.id, {
              ...edicion.datos,
              nombre: edicion.datos.nombre.trim(),
              descripcion: edicion.datos.descripcion?.trim() || null,
            });
            onClase(guardada);
            setEdicion(null);
            setError(null);
            setAviso(`Se guardó ${guardada.id}. Los nombres de sus variantes no cambian.`);
          }}
        >
          <CamposClase datos={edicion.datos} onCambio={(datos) => setEdicion({ que: "clase", datos })} />
        </FormularioModal>
      )}
      {edicion?.que === "puntaje" && (
        <FormularioModal
          titulo={`Puntaje de ${edicion.tipo.nombre}`}
          textoConfirmar="Guardar"
          listo={Number.isInteger(edicion.puntaje) && edicion.puntaje >= 0}
          onCerrar={() => setEdicion(null)}
          onConfirmar={async () => {
            onTipo(await api.editarTipo(actor.id, edicion.tipo.id, { ...datosDe(edicion.tipo), puntaje: edicion.puntaje }));
            setEdicion(null);
            setAviso(`Se guardó el puntaje de ${edicion.tipo.id}.`);
          }}
        >
          <Campo etiqueta="Puntaje">
            <input
              type="number"
              min={0}
              value={edicion.puntaje}
              onChange={(e) => setEdicion({ ...edicion, puntaje: Number(e.target.value) })}
              style={estiloInput}
            />
          </Campo>
        </FormularioModal>
      )}
      {edicion?.que === "garantias" && (
        <FormularioModal
          titulo={`Garantías de ${edicion.tipo.nombre}`}
          textoConfirmar="Guardar"
          listo={edicion.con >= 0 && edicion.sin >= 0}
          onCerrar={() => setEdicion(null)}
          onConfirmar={async () => {
            onTipo(
              await api.editarTipo(actor.id, edicion.tipo.id, {
                ...datosDe(edicion.tipo),
                garantia_con_checkin: edicion.con,
                garantia_sin_checkin: edicion.sin,
              }),
            );
            setEdicion(null);
            setAviso(`Se guardaron las garantías de ${edicion.tipo.id}.`);
          }}
        >
          <Campo etiqueta="Garantía con check-in (días)">
            <input type="number" min={0} value={edicion.con} onChange={(e) => setEdicion({ ...edicion, con: Number(e.target.value) })} style={estiloInput} />
          </Campo>
          <Campo etiqueta="Garantía sin check-in (días)">
            <input type="number" min={0} value={edicion.sin} onChange={(e) => setEdicion({ ...edicion, sin: Number(e.target.value) })} style={estiloInput} />
          </Campo>
        </FormularioModal>
      )}
      {preciosDe && (
        <PreciosPorModelo
          actor={actor}
          tipo={preciosDe}
          editable={editable && editaPrecio}
          modelosPermitidos={preciosDe.modelos_compatibles ?? undefined}
          onCerrar={() => setPreciosDe(null)}
          onGuardado={(tipo, cantidad) => {
            onTipo(tipo);
            setPreciosDe(null);
            setAviso(`Se guardaron ${cantidad} precios de ${tipo.id}.`);
          }}
        />
      )}
      {insumosDe && necesarios && (
        <VentanaInsumosNecesarios
          actor={actor}
          tipo={insumosDe}
          datos={necesarios}
          editable={necesarios.editable && permitidas.editar}
          onCerrar={() => setInsumosDe(null)}
          onGuardado={(previstos, requisitos, cantidad) => {
            onNecesarios(conInsumosDelTipo(necesarios, insumosDe.id, previstos, requisitos));
            setAviso(`Se guardaron los repuestos necesarios de ${insumosDe.id} (${cantidad} ${cantidad === 1 ? "cambio" : "cambios"}).`);
            setInsumosDe(null);
          }}
        />
      )}
    </section>
  );
}

function TablaPorVariante({
  tipos,
  valor,
  accion,
}: {
  tipos: TipoReparacion[];
  valor: (tipo: TipoReparacion) => React.ReactNode;
  accion?: (tipo: TipoReparacion) => React.ReactNode;
}) {
  if (tipos.length === 0) return <p style={nota}>Sin variantes.</p>;
  return (
    <table style={{ borderCollapse: "collapse", fontSize: "0.85rem" }}>
      <tbody>
        {tipos.map((tipo) => (
          <tr key={tipo.id}>
            <td style={{ ...celda, fontWeight: 600 }}>{tipo.variante_nombre ?? tipo.nombre}</td>
            <td style={celda}>{valor(tipo)}</td>
            {accion && <td style={celda}>{accion(tipo)}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
