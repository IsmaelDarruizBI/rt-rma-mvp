/**
 * Configuración → Precios (DEC-AJ-58, P-37): la matriz editable de precios
 * por modelo, como una planilla. Filas: los modelos (primera versión,
 * Apple); columnas: los Tipos de Reparación con su Variante; celdas: el
 * precio vigente.
 *
 * - Se elige una celda o un rango con el mouse o el teclado (flechas, Mayús
 *   para extender, Tab, Enter o F2 para editar, Supr para vaciar). La celda
 *   activa queda siempre a la vista: la matriz se desplaza sola, como una
 *   planilla.
 * - Copiar (Ctrl+C) lleva el rango a una planilla; pegar (Ctrl+V) trae un
 *   rango de Google Sheets o Excel desde la celda elegida. Un solo valor
 *   pegado sobre un rango lo llena entero.
 * - Celdas sin compatibilidad activa o de modelos de baja: no se editan.
 * - «Revisar cambios» pide la vista previa de la importación (DEC-AJ-13) con
 *   solo las celdas cambiadas; muestra anterior → nuevo, errores, avisos y
 *   los precios que otro usuario cambió desde que se cargó la matriz.
 * - «Guardar» aplica todo o nada, auditado como una importación, con la
 *   huella de la vista previa: si otro usuario cambió alguno de esos precios
 *   en el medio, no se guarda nada (409) y los cambios quedan en la matriz.
 * - Vaciar una celda no retira el precio: eso sigue en el editor individual.
 *
 * Ver y filtrar: con consultar Tipos y modelos. Editar y guardar: con
 * «Gestionar precios» y la base PostgreSQL (en el modo JSON es de lectura).
 */

import {
  type ClipboardEvent,
  type CSSProperties,
  type KeyboardEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { ApiError } from "../../api/client";
import * as api from "../../api/configuracion";
import type { CambioConfiguracion, ModeloAdmin, VistaPreviaImportacion } from "../../api/configuracion";
import { Mensajes, mensajeDe, useComando } from "../../components/FormularioModal";
import { Boton, colores, estiloInput, fechaCorta, importe } from "../../components/ui";
import { puede } from "../../lib/roles";
import type { TipoReparacion, Usuario } from "../../types/api";
import { planillaPegada, textoObservacion, textoResumen } from "./importacionPrecios";
import {
  type CambioCelda,
  type ColumnaPrecio,
  type Conflicto,
  type EstadoCelda,
  FILTROS_VACIOS,
  type FilaPrecio,
  type Filtros,
  type Posicion,
  type Rango,
  celdasDeTexto,
  cambiosDeMatriz,
  claveCelda,
  columnasDeMatriz,
  conflictosDeVista,
  consultaMatriz,
  dentroDelRango,
  desplazamientoParaVer,
  esEditable,
  estadoDeCelda,
  evaluarEdicion,
  filasDeMatriz,
  filtrarColumnas,
  filtrarFilas,
  normalizarPrecio,
  opcionesDeFiltro,
  pegarCeldas,
  planillaDeCambios,
  rangoNormalizado,
  resumenDeMatriz,
  textoDeRango,
  textoParaCopiar,
} from "./matrizDePrecios";

const INICIO: Rango = { desde: { fila: 0, columna: 0 }, hasta: { fila: 0, columna: 0 } };

const FONDO: Record<EstadoCelda, string> = {
  CARGADO: "#ffffff",
  PENDIENTE: "#fffbeb",
  INCOMPATIBLE: "#f3f4f6",
  MODELO_DE_BAJA: "#e5e7eb",
};

const DESCRIPCION: Record<EstadoCelda, string> = {
  CARGADO: "Precio cargado",
  PENDIENTE: "Sin precio: el trabajo queda con precio pendiente o manual",
  INCOMPATIBLE: "Sin compatibilidad activa: no se edita",
  MODELO_DE_BAJA: "Modelo de baja: no se edita",
};

const celdaBase: CSSProperties = {
  border: `1px solid ${colores.borde}`,
  padding: "0.2rem 0.35rem",
  minWidth: 84,
  height: 28,
  textAlign: "right",
  fontSize: "0.82rem",
  whiteSpace: "nowrap",
  cursor: "cell",
  userSelect: "none",
};

const encabezadoBase: CSSProperties = {
  position: "sticky",
  top: 0,
  zIndex: 2,
  background: colores.fondo,
  border: `1px solid ${colores.borde}`,
  padding: "0.3rem 0.4rem",
  fontSize: "0.75rem",
  fontWeight: 600,
  textAlign: "center",
  verticalAlign: "bottom",
  minWidth: 84,
  maxWidth: 140,
  whiteSpace: "normal",
};

const primeraColumna: CSSProperties = {
  position: "sticky",
  left: 0,
  zIndex: 1,
  background: colores.fondo,
  border: `1px solid ${colores.borde}`,
  padding: "0.2rem 0.5rem",
  fontSize: "0.8rem",
  textAlign: "left",
  whiteSpace: "nowrap",
};

function numero(precio: string): string {
  return Number(precio).toLocaleString("es-AR", { maximumFractionDigits: 2 });
}

interface Revision {
  vista: VistaPreviaImportacion;
  cambios: CambioCelda[];
  conflictos: Conflicto[];
}

export function MatrizPrecios({ actor }: { actor: Usuario }) {
  const [tipos, setTipos] = useState<TipoReparacion[] | null>(null);
  const [modelos, setModelos] = useState<ModeloAdmin[] | null>(null);
  const [escribible, setEscribible] = useState(false);
  const [errorCarga, setErrorCarga] = useState<string | null>(null);
  const [ediciones, setEdicionesBase] = useState<Record<string, string>>({});
  const [filtros, setFiltros] = useState<Filtros>(FILTROS_VACIOS);
  const [rango, setRango] = useState<Rango>(INICIO);
  const [borrador, setBorrador] = useState<string | null>(null);
  const borradorRef = useRef<string | null>(null);
  const [revision, setRevision] = useState<Revision | null>(null);
  const [guardando, setGuardando] = useState(false);
  const [historial, setHistorial] = useState<{
    titulo: string;
    cambios: CambioConfiguracion[] | null;
    error: string | null;
  } | null>(null);
  const { error, setError, aviso, setAviso, ocupado, ejecutar } = useComando();
  const grilla = useRef<HTMLDivElement>(null);

  const gestiona = puede(actor, "PRECIOS_GESTIONAR", ["ADMINISTRADOR"]);
  const puedeEditar = gestiona && escribible;

  const cargar = useCallback(
    () =>
      Promise.all([api.obtenerCatalogo(), api.obtenerModelosAdmin()])
        .then(([catalogo, lista]) => {
          setErrorCarga(null);
          setTipos(catalogo.tipos);
          setModelos(lista.modelos);
          setEscribible(catalogo.editable && lista.editable);
        })
        .catch((causa: unknown) => setErrorCarga(mensajeDe(causa))),
    [],
  );
  useEffect(() => {
    void cargar();
  }, [cargar]);

  const columnasTodas = useMemo(() => columnasDeMatriz(tipos ?? []), [tipos]);
  const filasTodas = useMemo(() => filasDeMatriz(modelos ?? []), [modelos]);
  const columnas = useMemo(() => filtrarColumnas(columnasTodas, filtros), [columnasTodas, filtros]);
  const filas = useMemo(() => filtrarFilas(filasTodas, filtros), [filasTodas, filtros]);
  const opciones = useMemo(() => opcionesDeFiltro(filasTodas, columnasTodas), [filasTodas, columnasTodas]);
  const resumen = useMemo(() => resumenDeMatriz(filasTodas, columnasTodas), [filasTodas, columnasTodas]);
  const { cambios, errores } = useMemo(
    () => cambiosDeMatriz(filasTodas, columnasTodas, ediciones),
    [filasTodas, columnasTodas, ediciones],
  );
  const cambiadas = useMemo(() => new Set(cambios.map((c) => claveCelda(c.tipo, c.modelo))), [cambios]);
  const conError = useMemo(
    () => new Map(errores.map((e) => [claveCelda(e.tipo, e.modelo), e.mensaje])),
    [errores],
  );
  const enConflicto = useMemo(
    () => new Set((revision?.conflictos ?? []).map((c) => claveCelda(c.tipo, c.modelo))),
    [revision],
  );

  // Con otros filtros, la selección vuelve a la primera celda.
  useEffect(() => {
    setRango(INICIO);
  }, [filas.length, columnas.length]);

  // Como en una planilla: la celda activa queda siempre a la vista. Se
  // desplaza solo el contenedor de la matriz (nunca la página), lo justo y en
  // el eje que hace falta, descontando el encabezado y la primera columna
  // fijos. El foco y la selección no cambian.
  useEffect(() => {
    const contenedor = grilla.current;
    const celda = contenedor?.querySelector<HTMLElement>(
      `[data-celda="${rango.hasta.fila}-${rango.hasta.columna}"]`,
    );
    if (!contenedor || !celda) return;
    const caja = celda.getBoundingClientRect();
    const marco = contenedor.getBoundingClientRect();
    const encabezado = contenedor.querySelector("thead")?.getBoundingClientRect().height ?? 0;
    const primera = contenedor.querySelector("tbody th")?.getBoundingClientRect().width ?? 0;
    const destino = desplazamientoParaVer(
      {
        izquierda: Math.round(caja.left - marco.left - contenedor.clientLeft + contenedor.scrollLeft),
        arriba: Math.round(caja.top - marco.top - contenedor.clientTop + contenedor.scrollTop),
        ancho: Math.round(caja.width),
        alto: Math.round(caja.height),
      },
      {
        izquierda: contenedor.scrollLeft,
        arriba: contenedor.scrollTop,
        ancho: contenedor.clientWidth,
        alto: contenedor.clientHeight,
      },
      { izquierda: Math.round(primera), arriba: Math.round(encabezado) },
    );
    if (destino) contenedor.scrollTo({ left: destino.izquierda, top: destino.arriba });
  }, [rango.hasta.fila, rango.hasta.columna, filas.length, columnas.length]);

  /** Toda edición invalida la revisión anterior. */
  const setEdiciones = (actualizar: (previas: Record<string, string>) => Record<string, string>) => {
    setEdicionesBase(actualizar);
    setRevision(null);
  };

  const activa = rango.hasta;
  const filaActiva: FilaPrecio | undefined = filas[activa.fila];
  const columnaActiva: ColumnaPrecio | undefined = columnas[activa.columna];

  const textoDe = (columna: ColumnaPrecio, fila: FilaPrecio): string => {
    const clave = claveCelda(columna.id, fila.id);
    if (ediciones[clave] !== undefined) return ediciones[clave];
    const vigente = normalizarPrecio(columna.precios[fila.id]);
    return vigente === null ? "" : textoParaCopiar(vigente);
  };

  const enfocar = () => window.setTimeout(() => grilla.current?.focus(), 0);

  const mover = (df: number, dc: number, extender = false) => {
    if (filas.length === 0 || columnas.length === 0) return;
    const destino: Posicion = {
      fila: Math.min(Math.max(activa.fila + df, 0), filas.length - 1),
      columna: Math.min(Math.max(activa.columna + dc, 0), columnas.length - 1),
    };
    setRango((previo) => ({ desde: extender ? previo.desde : destino, hasta: destino }));
  };

  const empezarEdicion = (inicial?: string) => {
    if (!puedeEditar || !filaActiva || !columnaActiva) return;
    if (!esEditable(estadoDeCelda(columnaActiva, filaActiva))) {
      setAviso(DESCRIPCION[estadoDeCelda(columnaActiva, filaActiva)]);
      return;
    }
    const valor = inicial ?? textoDe(columnaActiva, filaActiva);
    borradorRef.current = valor;
    setBorrador(valor);
  };

  const confirmarEdicion = () => {
    const valor = borradorRef.current;
    if (valor === null || !filaActiva || !columnaActiva) return;
    borradorRef.current = null;
    setBorrador(null);
    const clave = claveCelda(columnaActiva.id, filaActiva.id);
    const vigente = columnaActiva.precios[filaActiva.id];
    setEdiciones((previas) => {
      const siguientes = { ...previas };
      // Igual al vigente: no queda como edición.
      if (evaluarEdicion(vigente, valor).tipo === "SIN_CAMBIO" && (valor.trim() === "" || vigente !== undefined)) {
        delete siguientes[clave];
      } else {
        siguientes[clave] = valor.trim();
      }
      return siguientes;
    });
  };

  const cancelarEdicion = () => {
    borradorRef.current = null;
    setBorrador(null);
    enfocar();
  };

  const vaciarRango = () => {
    if (!puedeEditar) return;
    const { desde, hasta } = rangoNormalizado(rango);
    setEdiciones((previas) => {
      const siguientes = { ...previas };
      for (let f = desde.fila; f <= hasta.fila && f < filas.length; f++) {
        for (let c = desde.columna; c <= hasta.columna && c < columnas.length; c++) {
          const fila = filas[f];
          const columna = columnas[c];
          if (!esEditable(estadoDeCelda(columna, fila))) continue;
          const clave = claveCelda(columna.id, fila.id);
          // Sin precio vigente, vaciar es deshacer; con precio, queda el error.
          if (columna.precios[fila.id] === undefined) delete siguientes[clave];
          else siguientes[clave] = "";
        }
      }
      return siguientes;
    });
  };

  const alTeclado = (evento: KeyboardEvent<HTMLDivElement>) => {
    if (borrador !== null) return;
    const extender = evento.shiftKey;
    const teclas: Record<string, () => void> = {
      ArrowUp: () => mover(-1, 0, extender),
      ArrowDown: () => mover(1, 0, extender),
      ArrowLeft: () => mover(0, -1, extender),
      ArrowRight: () => mover(0, 1, extender),
      Tab: () => mover(0, extender ? -1 : 1),
      Enter: () => empezarEdicion(),
      F2: () => empezarEdicion(),
      Delete: vaciarRango,
      Backspace: vaciarRango,
      Escape: () => setRango({ desde: activa, hasta: activa }),
    };
    const accion = teclas[evento.key];
    if (accion) {
      evento.preventDefault();
      accion();
      return;
    }
    if (evento.key.length === 1 && !evento.ctrlKey && !evento.metaKey && !evento.altKey) {
      evento.preventDefault();
      empezarEdicion(evento.key);
    }
  };

  const alTecladoDeEdicion = (evento: KeyboardEvent<HTMLInputElement>) => {
    evento.stopPropagation();
    if (evento.key === "Enter" || evento.key === "Tab") {
      evento.preventDefault();
      confirmarEdicion();
      if (evento.key === "Enter") mover(evento.shiftKey ? -1 : 1, 0);
      else mover(0, evento.shiftKey ? -1 : 1);
      enfocar();
    } else if (evento.key === "Escape") {
      evento.preventDefault();
      cancelarEdicion();
    }
  };

  const alCopiar = (evento: ClipboardEvent<HTMLDivElement>) => {
    if (borrador !== null || filas.length === 0 || columnas.length === 0) return;
    evento.preventDefault();
    evento.clipboardData.setData("text/plain", textoDeRango(rango, filas, columnas, textoDe));
    setAviso("Se copió el rango: pegalo en Google Sheets o Excel.");
  };

  const alPegar = (evento: ClipboardEvent<HTMLDivElement>) => {
    if (borrador !== null) return;
    evento.preventDefault();
    if (!puedeEditar) {
      setAviso("La matriz es de solo lectura para tu usuario.");
      return;
    }
    const valores = celdasDeTexto(evento.clipboardData.getData("text/plain"));
    const resultado = pegarCeldas(valores, rango, filas, columnas);
    const pegadas = Object.keys(resultado.ediciones).length;
    setEdiciones((previas) => ({ ...previas, ...resultado.ediciones }));
    const notas = [
      resultado.omitidas > 0 ? `${resultado.omitidas} celdas no editables se saltearon` : "",
      resultado.fuera > 0 ? `${resultado.fuera} valores quedaban fuera de la matriz` : "",
    ].filter(Boolean);
    setAviso(`Se pegaron ${pegadas} celdas${notas.length ? ` (${notas.join("; ")})` : ""}. Revisá los cambios antes de guardar.`);
  };

  const alPresionar = (posicion: Posicion, extender: boolean) => {
    if (borrador !== null) confirmarEdicion();
    setRango((previo) => ({ desde: extender ? previo.desde : posicion, hasta: posicion }));
    enfocar();
  };

  const revisar = () => {
    if (cambios.length === 0 || errores.length > 0) return;
    const enviados = cambios;
    const planilla = planillaPegada(planillaDeCambios(enviados));
    if (!planilla) return;
    void ejecutar(
      () => api.previsualizarImportacion(consultaMatriz(actor.id), planilla.cuerpo),
      "Revisá los cambios y guardalos.",
    ).then((vista) => {
      if (vista) setRevision({ vista, cambios: enviados, conflictos: conflictosDeVista(vista, enviados) });
    });
  };

  const puedeGuardar =
    revision !== null &&
    revision.vista.aplicable &&
    revision.vista.editable !== false &&
    revision.conflictos.length === 0 &&
    Boolean(revision.vista.huella);

  const guardar = async () => {
    if (!revision || !puedeGuardar) return;
    const planilla = planillaPegada(planillaDeCambios(revision.cambios));
    if (!planilla) return;
    setGuardando(true);
    setError(null);
    setAviso(null);
    try {
      const resultado = await api.aplicarImportacion(
        consultaMatriz(actor.id, revision.vista.huella),
        planilla.cuerpo,
      );
      setRevision(null);
      setEdicionesBase({});
      setAviso(
        `Se guardaron ${resultado.importacion.nuevos} precios nuevos y ${resultado.importacion.actualizados} actualizados (importación ${resultado.importacion.id.slice(0, 8)}).`,
      );
      await cargar();
    } catch (causa) {
      setRevision(null);
      if (causa instanceof ApiError && causa.codigo === "CONFLICTO_CONCURRENTE") {
        setError(`${causa.message} Tus cambios siguen en la matriz: recargá los precios y revisalos de nuevo.`);
      } else {
        setError(mensajeDe(causa));
      }
    } finally {
      setGuardando(false);
    }
  };

  const verHistorial = (titulo: string, clave?: string) => {
    setHistorial({ titulo, cambios: null, error: null });
    api
      .obtenerCambios("PRECIO_MODELO", clave)
      .then((lista) => setHistorial({ titulo, cambios: lista, error: null }))
      .catch((causa: unknown) => setHistorial({ titulo, cambios: null, error: mensajeDe(causa) }));
  };

  if (errorCarga) {
    return (
      <section>
        <h2 style={{ marginTop: 0 }}>Precios</h2>
        <p role="alert">{errorCarga}</p>
        <Boton variante="secundario" onClick={() => void cargar()}>
          Reintentar
        </Boton>
      </section>
    );
  }
  if (tipos === null || modelos === null) return <p>Cargando precios…</p>;

  const seleccion = rangoNormalizado(rango);
  const celdasElegidas =
    (seleccion.hasta.fila - seleccion.desde.fila + 1) * (seleccion.hasta.columna - seleccion.desde.columna + 1);

  return (
    <section style={{ display: "grid", gap: "0.75rem", minWidth: 0 }}>
      <div>
        <h2 style={{ margin: "0 0 0.25rem" }}>Precios</h2>
        <p style={{ margin: 0, fontSize: "0.85rem", color: colores.suave }}>
          Precios de reparación por modelo (iPhone). {filasTodas.length} modelos · {columnasTodas.length} Tipos ·{" "}
          {resumen.CARGADO} precios cargados · {resumen.PENDIENTE} sin precio · {resumen.INCOMPATIBLE} combinaciones
          no compatibles
          {resumen.MODELO_DE_BAJA > 0 ? ` · ${resumen.MODELO_DE_BAJA} de modelos de baja` : ""}.
        </p>
        {!puedeEditar && (
          <p style={{ margin: "0.35rem 0 0", fontSize: "0.85rem", color: colores.alerta }}>
            {gestiona
              ? "En este entorno los catálogos son de solo lectura."
              : "Solo lectura: para editar precios hace falta «Gestionar precios»."}
          </p>
        )}
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "end" }}>
        <Filtro etiqueta="Marca" valor={filtros.marca} opciones={opciones.marcas}
          onCambio={(marca) => setFiltros({ ...filtros, marca })} />
        <label style={{ display: "grid", gap: "0.15rem", fontSize: "0.8rem" }}>
          Modelo
          <input
            style={{ ...estiloInput, width: 180 }}
            value={filtros.modelo}
            placeholder="iPhone 13, MOD-0012…"
            onChange={(e) => setFiltros({ ...filtros, modelo: e.target.value })}
          />
        </label>
        <Filtro etiqueta="Tipo de Reparación" valor={filtros.tipo} opciones={opciones.tipos}
          onCambio={(tipo) => setFiltros({ ...filtros, tipo })} />
        <Filtro etiqueta="Variante" valor={filtros.variante} opciones={opciones.variantes}
          onCambio={(variante) => setFiltros({ ...filtros, variante })} />
        <Boton variante="secundario" onClick={() => setFiltros(FILTROS_VACIOS)}
          disabled={filtros === FILTROS_VACIOS}>
          Limpiar filtros
        </Boton>
      </div>

      <Leyenda />

      <div
        ref={grilla}
        tabIndex={0}
        role="grid"
        aria-label="Matriz de precios por modelo"
        aria-rowcount={filas.length + 1}
        aria-colcount={columnas.length + 1}
        onKeyDown={alTeclado}
        onCopy={alCopiar}
        onPaste={alPegar}
        style={{
          overflow: "auto",
          maxHeight: "65vh",
          border: `1px solid ${colores.borde}`,
          borderRadius: 6,
          outline: "none",
        }}
      >
        {filas.length === 0 || columnas.length === 0 ? (
          <p style={{ padding: "0.75rem", margin: 0 }}>Ningún modelo o Tipo coincide con los filtros.</p>
        ) : (
          <table style={{ borderCollapse: "collapse" }}>
            <thead>
              <tr>
                <th style={{ ...encabezadoBase, ...primeraColumna, zIndex: 3, top: 0, textAlign: "left" }}>Modelo</th>
                {columnas.map((columna) => (
                  <th key={columna.id} style={encabezadoBase} title={`${columna.id} · ${columna.nombre}`}>
                    {columna.tipo}
                    {columna.variante && (
                      <span style={{ display: "block", fontWeight: 400, color: colores.suave }}>{columna.variante}</span>
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filas.map((fila, f) => (
                <tr key={fila.id}>
                  <th scope="row" style={{ ...primeraColumna, color: fila.activo ? colores.texto : colores.suave }}
                    title={fila.id}>
                    {fila.nombre}
                    {!fila.activo && " (de baja)"}
                  </th>
                  {columnas.map((columna, c) => {
                    const clave = claveCelda(columna.id, fila.id);
                    const estado = estadoDeCelda(columna, fila);
                    const posicion = { fila: f, columna: c };
                    const esActiva = f === activa.fila && c === activa.columna;
                    const elegida = dentroDelRango(rango, posicion);
                    const cambiada = cambiadas.has(clave);
                    const errorCelda = conError.get(clave);
                    const conflicto = enConflicto.has(clave);
                    const vigente = normalizarPrecio(columna.precios[fila.id]);
                    const texto = ediciones[clave];
                    const estilo: CSSProperties = {
                      ...celdaBase,
                      background: errorCelda || conflicto
                        ? "#fef2f2"
                        : cambiada
                          ? "#dbeafe"
                          : elegida && celdasElegidas > 1
                            ? "#eef2ff"
                            : FONDO[estado],
                      color: esEditable(estado) ? colores.texto : "#9ca3af",
                      fontWeight: cambiada ? 600 : 400,
                      outline: esActiva ? `2px solid ${colores.acento}` : undefined,
                      outlineOffset: -2,
                      boxShadow: errorCelda || conflicto ? `inset 0 0 0 1px ${colores.error}` : undefined,
                    };
                    const titulo = [
                      `${columna.nombre} · ${fila.nombre} (${clave})`,
                      DESCRIPCION[estado],
                      vigente !== null ? `Vigente: ${importe(vigente)}` : "",
                      errorCelda ?? "",
                      conflicto ? "Otro usuario cambió este precio: recargá los precios." : "",
                    ].filter(Boolean).join("\n");
                    return (
                      <td
                        key={columna.id}
                        role="gridcell"
                        data-celda={`${f}-${c}`}
                        aria-selected={elegida}
                        title={titulo}
                        style={estilo}
                        onMouseDown={(e) => {
                          if (esActiva && borrador !== null) return;
                          e.preventDefault();
                          alPresionar(posicion, e.shiftKey);
                        }}
                        onMouseEnter={(e) => {
                          if (e.buttons === 1 && borrador === null) setRango((previo) => ({ desde: previo.desde, hasta: posicion }));
                        }}
                        onDoubleClick={() => empezarEdicion()}
                      >
                        {esActiva && borrador !== null ? (
                          <input
                            autoFocus
                            aria-label={`Precio de ${columna.nombre} para ${fila.nombre}`}
                            value={borrador}
                            onChange={(e) => {
                              borradorRef.current = e.target.value;
                              setBorrador(e.target.value);
                            }}
                            onKeyDown={alTecladoDeEdicion}
                            onBlur={confirmarEdicion}
                            style={{ width: "100%", border: "none", outline: "none", textAlign: "right", font: "inherit", background: "transparent" }}
                          />
                        ) : texto !== undefined ? (
                          texto === "" ? "—" : texto
                        ) : vigente !== null ? (
                          numero(vigente)
                        ) : estado === "PENDIENTE" ? (
                          <span style={{ color: colores.alerta, fontSize: "0.75rem" }}>sin precio</span>
                        ) : (
                          "·"
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <p style={{ margin: 0, fontSize: "0.78rem", color: colores.suave }}>
        Elegí con el mouse o las flechas (Mayús extiende el rango); escribí o Enter para editar; Ctrl+C / Ctrl+V
        copia y pega rangos de Google Sheets o Excel. Vaciar una celda no retira el precio: se retira desde
        «Tipos de reparación → Precios por modelo».
        {filaActiva && columnaActiva && ` Celda: ${columnaActiva.nombre} · ${filaActiva.nombre}.`}
      </p>

      {puedeEditar && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
          <Boton onClick={revisar} disabled={ocupado || guardando || cambios.length === 0 || errores.length > 0}>
            Revisar {cambios.length} {cambios.length === 1 ? "cambio" : "cambios"}
          </Boton>
          <Boton variante="secundario" disabled={ocupado || guardando || Object.keys(ediciones).length === 0}
            onClick={() => {
              setEdiciones(() => ({}));
              setAviso("Se descartaron los cambios sin guardar.");
            }}>
            Descartar cambios
          </Boton>
          <Boton variante="secundario" disabled={ocupado || guardando}
            onClick={() => void cargar().then(() => setAviso("Se recargaron los precios vigentes (tus cambios siguen)."))}>
            Recargar precios
          </Boton>
          {errores.length > 0 && (
            <span style={{ color: colores.error, fontSize: "0.85rem" }}>
              {errores.length} {errores.length === 1 ? "celda tiene" : "celdas tienen"} un valor inválido: corregilas
              para revisar.
            </span>
          )}
        </div>
      )}

      <Mensajes error={error} aviso={aviso} />

      {errores.length > 0 && (
        <ul style={{ margin: 0, paddingLeft: "1.1rem", fontSize: "0.82rem", color: colores.error, maxHeight: 160, overflowY: "auto" }}>
          {errores.slice(0, 50).map((e) => (
            <li key={claveCelda(e.tipo, e.modelo)}>
              {nombreDe(columnasTodas, filasTodas, e.tipo, e.modelo)}: {e.mensaje}
            </li>
          ))}
        </ul>
      )}

      {revision && (
        <RevisionCambios
          revision={revision}
          columnas={columnasTodas}
          filas={filasTodas}
          puedeGuardar={puedeGuardar}
          guardando={guardando}
          onGuardar={() => void guardar()}
          onCancelar={() => setRevision(null)}
        />
      )}

      {gestiona && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
          <Boton variante="secundario" disabled={!filaActiva || !columnaActiva}
            onClick={() =>
              filaActiva && columnaActiva &&
              verHistorial(`${columnaActiva.nombre} · ${filaActiva.nombre}`, claveCelda(columnaActiva.id, filaActiva.id))
            }>
            Historial de la celda
          </Boton>
          <Boton variante="secundario" onClick={() => verHistorial("Últimos cambios de precios")}>
            Últimos cambios de precios
          </Boton>
        </div>
      )}
      {historial && <Historial {...historial} onCerrar={() => setHistorial(null)} />}
    </section>
  );
}

function nombreDe(
  columnas: readonly ColumnaPrecio[],
  filas: readonly FilaPrecio[],
  tipo: string,
  modelo: string,
): string {
  const columna = columnas.find((c) => c.id === tipo);
  const fila = filas.find((f) => f.id === modelo);
  return `${columna?.nombre ?? tipo} · ${fila?.nombre ?? modelo}`;
}

function Filtro({
  etiqueta,
  valor,
  opciones,
  onCambio,
}: {
  etiqueta: string;
  valor: string;
  opciones: readonly string[];
  onCambio: (valor: string) => void;
}) {
  return (
    <label style={{ display: "grid", gap: "0.15rem", fontSize: "0.8rem" }}>
      {etiqueta}
      <select style={{ ...estiloInput, width: "auto", minWidth: 140 }} value={valor} onChange={(e) => onCambio(e.target.value)}>
        <option value="">Todos</option>
        {opciones.map((opcion) => (
          <option key={opcion} value={opcion}>
            {opcion}
          </option>
        ))}
      </select>
    </label>
  );
}

function Leyenda() {
  const muestra = (fondo: string, texto: string, borde?: string) => (
    <span style={{ display: "inline-flex", alignItems: "center", gap: "0.3rem" }}>
      <span style={{ width: 14, height: 14, background: fondo, border: `1px solid ${borde ?? colores.borde}`, display: "inline-block" }} />
      {texto}
    </span>
  );
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.9rem", fontSize: "0.78rem", color: colores.suave }}>
      {muestra(FONDO.CARGADO, "Precio cargado")}
      {muestra(FONDO.PENDIENTE, "Sin precio")}
      {muestra(FONDO.INCOMPATIBLE, "No compatible (no se edita)")}
      {muestra(FONDO.MODELO_DE_BAJA, "Modelo de baja")}
      {muestra("#dbeafe", "Cambiado, sin guardar")}
      {muestra("#fef2f2", "Valor inválido o en conflicto", colores.error)}
    </div>
  );
}

function RevisionCambios({
  revision,
  columnas,
  filas,
  puedeGuardar,
  guardando,
  onGuardar,
  onCancelar,
}: {
  revision: Revision;
  columnas: readonly ColumnaPrecio[];
  filas: readonly FilaPrecio[];
  puedeGuardar: boolean;
  guardando: boolean;
  onGuardar: () => void;
  onCancelar: () => void;
}) {
  const { vista, conflictos } = revision;
  return (
    <section
      aria-label="Resumen de cambios"
      style={{ border: `1px solid ${colores.borde}`, borderRadius: 6, padding: "0.75rem", background: colores.fondo }}
    >
      <h3 style={{ margin: "0 0 0.35rem", fontSize: "1rem" }}>Resumen de cambios</h3>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.85rem" }}>{textoResumen(vista.resumen)}.</p>
      {conflictos.length > 0 && (
        <div role="alert" style={{ color: colores.error, fontSize: "0.85rem", marginBottom: "0.5rem" }}>
          Otro usuario cambió {conflictos.length} de estos precios desde que cargaste la matriz. Recargá los precios y
          revisá de nuevo:
          <ul style={{ margin: "0.2rem 0 0", paddingLeft: "1.1rem" }}>
            {conflictos.map((c) => (
              <li key={claveCelda(c.tipo, c.modelo)}>
                {nombreDe(columnas, filas, c.tipo, c.modelo)}: viste {c.esperado ? importe(c.esperado) : "sin precio"}, ahora{" "}
                {c.actual ? importe(c.actual) : "sin precio"}
              </li>
            ))}
          </ul>
        </div>
      )}
      {vista.errores.length > 0 && (
        <ul style={{ color: colores.error, fontSize: "0.85rem", margin: "0 0 0.5rem", paddingLeft: "1.1rem" }}>
          {vista.errores.map((e, i) => (
            <li key={i}>{textoObservacion(e)}</li>
          ))}
        </ul>
      )}
      {vista.avisos.length > 0 && (
        <ul style={{ color: colores.alerta, fontSize: "0.85rem", margin: "0 0 0.5rem", paddingLeft: "1.1rem" }}>
          {vista.avisos.map((a, i) => (
            <li key={i}>{a.mensaje}</li>
          ))}
        </ul>
      )}
      {vista.cambios.length > 0 && (
        <div style={{ maxHeight: 260, overflowY: "auto", marginBottom: "0.5rem" }}>
          <table style={{ borderCollapse: "collapse", fontSize: "0.82rem", width: "100%" }}>
            <thead>
              <tr>
                {["Modelo", "Tipo de Reparación", "Anterior", "Nuevo", ""].map((t) => (
                  <th key={t} style={{ textAlign: "left", padding: "0.2rem 0.4rem", borderBottom: `1px solid ${colores.borde}` }}>
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {vista.cambios.map((c) => (
                <tr key={claveCelda(c.tipo_reparacion_id, c.modelo_equipo_id)}>
                  <td style={{ padding: "0.2rem 0.4rem" }}>{c.modelo}</td>
                  <td style={{ padding: "0.2rem 0.4rem" }}>
                    {columnas.find((col) => col.id === c.tipo_reparacion_id)?.nombre ?? c.tipo}
                  </td>
                  <td style={{ padding: "0.2rem 0.4rem" }}>{c.anterior ? importe(c.anterior) : "sin precio"}</td>
                  <td style={{ padding: "0.2rem 0.4rem", fontWeight: 600 }}>{importe(c.nuevo)}</td>
                  <td style={{ padding: "0.2rem 0.4rem", color: colores.suave }}>{c.estado === "NUEVO" ? "Nuevo" : "Cambia"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        <Boton onClick={onGuardar} disabled={!puedeGuardar || guardando}>
          {guardando ? "Guardando…" : `Guardar ${vista.cambios.length} ${vista.cambios.length === 1 ? "cambio" : "cambios"}`}
        </Boton>
        <Boton variante="secundario" onClick={onCancelar} disabled={guardando}>
          Seguir editando
        </Boton>
      </div>
      <p style={{ margin: "0.4rem 0 0", fontSize: "0.78rem", color: colores.suave }}>
        Se guarda todo o nada, con la auditoría de la importación. Las Órdenes no cambian: cada trabajo conserva su
        precio.
      </p>
    </section>
  );
}

function Historial({
  titulo,
  cambios,
  error,
  onCerrar,
}: {
  titulo: string;
  cambios: CambioConfiguracion[] | null;
  error: string | null;
  onCerrar: () => void;
}) {
  return (
    <section aria-label="Historial de precios" style={{ border: `1px solid ${colores.borde}`, borderRadius: 6, padding: "0.75rem" }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem", alignItems: "center" }}>
        <h3 style={{ margin: 0, fontSize: "1rem" }}>Historial · {titulo}</h3>
        <Boton variante="secundario" onClick={onCerrar}>
          Cerrar
        </Boton>
      </div>
      {error && <p role="alert">{error}</p>}
      {!error && cambios === null && <p>Cargando…</p>}
      {cambios && cambios.length === 0 && (
        <p style={{ fontSize: "0.85rem", color: colores.suave }}>Sin cambios registrados.</p>
      )}
      {cambios && cambios.length > 0 && (
        <ul style={{ margin: "0.5rem 0 0", paddingLeft: "1.1rem", fontSize: "0.82rem", maxHeight: 260, overflowY: "auto" }}>
          {cambios.slice(0, 100).map((c, i) => (
            <li key={i}>
              {fechaCorta(c.fecha)} · {c.clave}: {c.valor_anterior ? importe(c.valor_anterior) : "sin precio"} →{" "}
              {c.valor_nuevo ? importe(c.valor_nuevo) : "retirado"} · {c.usuario_id}
              {c.importacion_id ? ` · importación ${c.importacion_id.slice(0, 8)}` : " · edición individual"}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
