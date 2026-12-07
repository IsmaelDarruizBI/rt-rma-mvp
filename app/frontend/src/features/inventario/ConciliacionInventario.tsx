/**
 * Conciliación de inventario con el PDF del recuento (DEC-AJ-59 a 68,
 * etapa 4): nueva conciliación, vista previa, resolución de excepciones,
 * confirmación, resultado, historial y exclusiones.
 *
 * El backend lee el PDF, calcula el plan, los indicadores y las
 * excepciones, y aplica todo o nada revalidando la huella. Esta pantalla no
 * recalcula nada (`conciliacion.ts` solo filtra, ordena y rotula), no
 * permite elegir ajustes sueltos (qué queda sin ajustar lo decide el backend:
 * DEC-AJ-74), y nunca reintenta
 * sola una aplicación cuyo plan cambió.
 */

import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";

import * as api from "../../api/conciliaciones";
import type {
  Ausencias,
  ConciliacionAplicada,
  DetalleConciliacion,
  ExcepcionPlan,
  ExclusionInventario,
  Indicadores,
  LineaConciliacion,
  MovimientoConciliacion,
  ParametrosRecuento,
  ResumenConciliacion,
  VistaPrevia,
} from "../../api/conciliaciones";
import { ApiError } from "../../api/client";
import { obtenerInsumo } from "../../api/inventario";
import { Boton, Campo, Etiqueta, MensajeError, Panel, colores, estiloInput } from "../../components/ui";
import { puede } from "../../lib/roles";
import type { ReservaVigente, Usuario } from "../../types/api";
import type { VistaConciliacion } from "../ordenes-reparacion/rutas";
import {
  AYUDA_MARCA,
  type ErrorInterpretado,
  type FiltroLineas,
  type Marca,
  type Orden,
  ORDEN_INICIAL,
  TEXTO_ESTADO,
  TEXTO_MARCA,
  VISTAS_RAPIDAS,
  type VistaRapida,
  aCampoFecha,
  cambiarOrden,
  cantidadTexto,
  conteosPorVista,
  corteElegido,
  describirExcepcion,
  diferenciaTexto,
  esCargaInicial,
  exactitudMostrable,
  fechaDelPdf,
  fechaNegocio,
  filtrarLineas,
  interpretarError,
  jerarquia,
  marcasDe,
  negativosPorAusencia,
  separarExcepciones,
  textoSinAjustar,
  opcionesDeFiltro,
  ordenarLineas,
  porcentajeTexto,
  requiereMotivo,
  unidadesConSigno,
} from "./conciliacion";
import {
  type EnvioAplicar,
  type EstadoFlujo,
  FLUJO_INICIAL,
  envioParaAplicar,
  puedeAplicar,
  reintentoOfrecido,
  transicion,
} from "./flujoConciliacion";

/** Predeterminado del permiso (DEC-AJ-61); la API decide con la matriz vigente. */
const ROLES_CONCILIAR = ["ADMINISTRADOR", "COORDINADOR_RMA"];

export function puedeConciliar(actor: Usuario | null): boolean {
  return puede(actor, "INVENTARIO_CONCILIAR", ROLES_CONCILIAR);
}

function interpretar(
  fallo: unknown,
  contexto: "vista" | "aplicar" | "consulta" = "consulta",
): ErrorInterpretado {
  if (fallo instanceof ApiError) {
    return interpretarError(fallo.codigo, fallo.status, fallo.message, contexto);
  }
  return { titulo: "Ocurrió un error inesperado.", accion: "ninguna" };
}

function mensajeDe(fallo: unknown): string {
  return fallo instanceof ApiError ? fallo.message : "Ocurrió un error inesperado.";
}

const celda = { padding: "0.35rem 0.5rem 0.35rem 0", verticalAlign: "top" } as const;
const derecha = { ...celda, textAlign: "right" as const, whiteSpace: "nowrap" as const };
const suave = { margin: 0, fontSize: "0.8rem", color: colores.suave } as const;

// --- Entrada -------------------------------------------------------------------

export function ConciliacionPanel({
  actor,
  vista,
  onNavegar,
}: {
  actor: Usuario | null;
  vista: VistaConciliacion;
  onNavegar: (vista: VistaConciliacion | null) => void;
}) {
  if (!puedeConciliar(actor)) {
    return (
      <Panel titulo="Conciliación de inventario">
        <p role="alert" style={{ margin: 0, color: colores.alerta, fontSize: "0.9rem" }}>
          Tu rol no tiene el permiso «Conciliar el inventario con un recuento
          físico». Pedíselo a Administración.
        </p>
        <div style={{ marginTop: "0.75rem" }}>
          <Boton variante="secundario" onClick={() => onNavegar(null)}>
            Volver a Inventario
          </Boton>
        </div>
      </Panel>
    );
  }
  const usuarioId = actor?.id ?? "";
  return (
    <div style={{ display: "grid", gap: "0.75rem", gridTemplateColumns: "minmax(0, 1fr)" }}>
      <nav
        aria-label="Conciliación de inventario"
        style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", alignItems: "center" }}
      >
        <Boton variante="secundario" onClick={() => onNavegar(null)}>
          ← Inventario
        </Boton>
        {(
          [
            ["nueva", "Conciliar inventario desde PDF"],
            ["historial", "Historial de conciliaciones"],
            ["exclusiones", "Exclusiones"],
          ] as const
        ).map(([destino, texto]) => {
          const actual = vista.vista === destino || (destino === "historial" && vista.vista === "detalle");
          return (
            <button
              key={destino}
              type="button"
              aria-current={actual ? "page" : undefined}
              onClick={() => onNavegar({ vista: destino })}
              style={{
                padding: "0.35rem 0.8rem",
                borderRadius: 6,
                border: `1px solid ${colores.borde}`,
                background: actual ? colores.acento : "transparent",
                color: actual ? "#fff" : colores.texto,
                cursor: "pointer",
              }}
            >
              {texto}
            </button>
          );
        })}
      </nav>
      {vista.vista === "nueva" && (
        <NuevaConciliacion
          usuarioId={usuarioId}
          onVerConciliacion={(codigo) => onNavegar({ vista: "detalle", codigo })}
        />
      )}
      {vista.vista === "historial" && (
        <HistorialConciliaciones
          usuarioId={usuarioId}
          onAbrir={(codigo) => onNavegar({ vista: "detalle", codigo })}
        />
      )}
      {vista.vista === "detalle" && (
        <DetalleHistorico
          usuarioId={usuarioId}
          codigo={vista.codigo}
          onVolver={() => onNavegar({ vista: "historial" })}
        />
      )}
      {vista.vista === "exclusiones" && <Exclusiones usuarioId={usuarioId} />}
    </div>
  );
}

// --- Nueva conciliación ------------------------------------------------------------

type Paso = "archivo" | "vista" | "resultado";

/**
 * El recuento en curso, para volver después de resolver una excepción en
 * otra pantalla (Productos, una Orden) sin elegir el PDF de nuevo: al
 * volver se recalcula la vista previa (la anterior ya no vale). Es de un
 * usuario: otro usuario en la misma pestaña no lo ve (QA etapa 4, F4).
 */
interface Borrador {
  usuarioId: string;
  archivo: File;
  campoFecha: string;
  motivo: string;
  conFecha: boolean;
}
let borrador: Borrador | null = null;

function NuevaConciliacion({
  usuarioId,
  onVerConciliacion,
}: {
  usuarioId: string;
  onVerConciliacion: (codigo: string) => void;
}) {
  // Se lee una sola vez, al montar: retomar no se repite (QA etapa 4, F3).
  const [retomar] = useState<Borrador | null>(() => {
    if (borrador && borrador.usuarioId !== usuarioId) borrador = null;
    return borrador;
  });
  const [archivo, setArchivo] = useState<File | null>(retomar?.archivo ?? null);
  const [vista, setVista] = useState<VistaPrevia | null>(null);
  const [sinFechaEnPdf, setSinFechaEnPdf] = useState(false);
  const [campoFecha, setCampoFecha] = useState(retomar?.campoFecha ?? "");
  const [motivo, setMotivo] = useState(retomar?.motivo ?? "");
  const [paso, setPaso] = useState<Paso>("archivo");
  // Vista previa, invalidación, errores y reintentos: `flujoConciliacion.ts`
  // (probado con node --test; QA etapa 4, F1).
  const [flujo, despachar] = useReducer(transicion, FLUJO_INICIAL);
  const [resultado, setResultado] = useState<ConciliacionAplicada | null>(null);
  const [aplicada, setAplicada] = useState<ResumenConciliacion | null>(null);

  const generadoEn = vista?.archivo.generado_en ?? null;
  const pideMotivo = vista !== null || sinFechaEnPdf ? requiereMotivo(generadoEn, campoFecha) : false;

  const calcular = useCallback(
    async (elegido: File, conFecha: boolean) => {
      const corte = conFecha ? corteElegido(generadoEn, campoFecha) : null;
      const nuevos: ParametrosRecuento = {
        usuarioId,
        nombre: elegido.name,
        corte,
        motivoCorte: conFecha && (corte || !generadoEn) ? motivo.trim() || null : null,
      };
      despachar({ tipo: "VISTA_INICIADA" });
      try {
        const respuesta = await api.previsualizar(elegido, nuevos);
        setVista(respuesta);
        setSinFechaEnPdf(respuesta.archivo.generado_en === null);
        setCampoFecha(aCampoFecha(corte ?? respuesta.archivo.generado_en));
        setPaso("vista");
        despachar({
          tipo: "VISTA_LISTA",
          vista: { parametros: nuevos, huella: respuesta.huella },
          aplicable: respuesta.aplicable && !respuesta.conciliacion_aplicada,
        });
        borrador = {
          usuarioId,
          archivo: elegido,
          campoFecha: aCampoFecha(corte ?? respuesta.archivo.generado_en),
          motivo: nuevos.motivoCorte ?? "",
          conFecha: corte !== null,
        };
      } catch (fallo) {
        const interpretado = interpretar(fallo, "vista");
        if (interpretado.accion === "indicar_fecha") setSinFechaEnPdf(true);
        despachar({ tipo: "VISTA_FALLIDA", error: interpretado });
      }
    },
    [usuarioId, generadoEn, campoFecha, motivo],
  );

  // Al volver con un recuento en curso, la vista previa se recalcula una vez.
  const retomado = useRef(false);
  useEffect(() => {
    if (retomado.current || !retomar) return;
    retomado.current = true;
    void calcular(retomar.archivo, retomar.conFecha);
    // Solo al montar: `calcular` cambia con cada vista previa.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const reiniciar = () => {
    borrador = null;
    despachar({ tipo: "REINICIADO" });
    setArchivo(null);
    setVista(null);
    setSinFechaEnPdf(false);
    setCampoFecha("");
    setMotivo("");
    setResultado(null);
    setAplicada(null);
    setPaso("archivo");
  };

  const aplicar = async (envio: EnvioAplicar, completo: boolean) => {
    if (!archivo) return;
    despachar({ tipo: "APLICACION_INICIADA", envio });
    try {
      const r = await api.aplicar(archivo, envio.parametros, envio.huella, completo);
      borrador = null;
      despachar({ tipo: "APLICACION_LISTA" });
      setResultado(r);
      try {
        setAplicada(await api.obtenerConciliacion(r.codigo, usuarioId));
      } catch {
        setAplicada(null);
      }
      setPaso("resultado");
    } catch (fallo) {
      despachar({ tipo: "APLICACION_FALLIDA", error: interpretar(fallo, "aplicar") });
    }
  };

  if (paso === "resultado" && resultado) {
    return (
      <ResultadoConciliacion
        resultado={resultado}
        aplicada={aplicada}
        onVer={() => onVerConciliacion(resultado.codigo)}
        onOtra={reiniciar}
      />
    );
  }

  const recalcular = () => {
    if (archivo) void calcular(archivo, vista !== null || sinFechaEnPdf);
  };
  const sinConfirmaciones = { recuentoCompleto: false, operacion: false };

  return (
    <>
      <Panel titulo="Conciliar inventario desde PDF">
        <p style={{ ...suave, marginBottom: "0.75rem" }}>
          Subí el PDF del recuento físico («Lista de Precios» del sistema de
          gestión). Se concilia todo el inventario: un producto que no figura en
          el PDF cuenta 0 al corte. La vista previa no modifica nada.
        </p>
        <Campo etiqueta="PDF del recuento (hasta 5 MB)">
          <input
            type="file"
            accept="application/pdf,.pdf"
            disabled={flujo.calculando || flujo.aplicando}
            onChange={(evento) => {
              const elegido = evento.target.files?.[0] ?? null;
              // Elegir otra vez el mismo archivo vuelve a leerlo (F2).
              evento.target.value = "";
              reiniciar();
              setArchivo(elegido);
              if (elegido) void calcular(elegido, false);
            }}
          />
        </Campo>
        {archivo && !vista && !sinFechaEnPdf && !flujo.calculando && (
          <p style={suave}>Archivo elegido: {archivo.name}</p>
        )}
        {flujo.calculando && (
          <p role="status" style={suave}>
            Leyendo el PDF y calculando la conciliación…
          </p>
        )}
        {archivo && (vista || sinFechaEnPdf) && (
          <DatosDelArchivo
            archivo={archivo}
            vista={vista}
            campoFecha={campoFecha}
            motivo={motivo}
            pideMotivo={pideMotivo}
            calculando={flujo.calculando}
            onFecha={(valor) => {
              setCampoFecha(valor);
              despachar({ tipo: "DATOS_CAMBIADOS" });
            }}
            onMotivo={(valor) => {
              setMotivo(valor);
              despachar({ tipo: "DATOS_CAMBIADOS" });
            }}
            onRecalcular={() => void calcular(archivo, true)}
          />
        )}
        {flujo.errorVista && (
          <ErrorConAccion
            error={flujo.errorVista}
            onVer={onVerConciliacion}
            onReintentarVista={
              archivo && !flujo.calculando && reintentoOfrecido(flujo, sinConfirmaciones) === "vista"
                ? recalcular
                : undefined
            }
          />
        )}
      </Panel>

      {vista && archivo && (
        <VistaPreviaConciliacion
          vista={vista}
          flujo={flujo}
          usuarioId={usuarioId}
          onDesactualizar={() => despachar({ tipo: "DATOS_CAMBIADOS" })}
          onRecalcular={() => void calcular(archivo, true)}
          onAplicar={aplicar}
          onVerConciliacion={onVerConciliacion}
        />
      )}
    </>
  );
}

function DatosDelArchivo({
  archivo,
  vista,
  campoFecha,
  motivo,
  pideMotivo,
  calculando,
  onFecha,
  onMotivo,
  onRecalcular,
}: {
  archivo: File;
  vista: VistaPrevia | null;
  campoFecha: string;
  motivo: string;
  pideMotivo: boolean;
  calculando: boolean;
  onFecha: (valor: string) => void;
  onMotivo: (valor: string) => void;
  onRecalcular: () => void;
}) {
  const leido = vista?.archivo;
  const faltaMotivo = pideMotivo && !motivo.trim();
  const faltaFecha = !campoFecha;
  return (
    <div
      style={{
        display: "grid",
        gap: "0.75rem",
        gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
        marginTop: "0.5rem",
      }}
    >
      <dl style={{ margin: 0, fontSize: "0.85rem", display: "grid", gridTemplateColumns: "auto 1fr", gap: "0.2rem 0.75rem" }}>
        <dt style={{ color: colores.suave }}>Archivo</dt>
        <dd style={{ margin: 0, wordBreak: "break-all" }}>{archivo.name}</dd>
        <dt style={{ color: colores.suave }}>Páginas</dt>
        <dd style={{ margin: 0 }}>{leido ? leido.paginas : "—"}</dd>
        <dt style={{ color: colores.suave }}>Filas</dt>
        <dd style={{ margin: 0 }}>{leido ? `${leido.filas} (${leido.sku_distintos} SKU distintos)` : "—"}</dd>
        <dt style={{ color: colores.suave }}>Unidades</dt>
        <dd style={{ margin: 0 }}>{leido ? cantidadTexto(leido.unidades) : "—"}</dd>
        <dt style={{ color: colores.suave }}>Generado el</dt>
        <dd style={{ margin: 0 }}>
          {leido?.generado_en ? fechaDelPdf(leido.generado_en) : <Etiqueta color={colores.alerta}>El PDF no tiene fecha</Etiqueta>}
        </dd>
      </dl>
      <div>
        <Campo etiqueta="Fecha efectiva del recuento (hora de Argentina)">
          <input
            id="fecha-efectiva-conciliacion"
            type="datetime-local"
            step={1}
            value={campoFecha}
            onChange={(evento) => onFecha(aCampoFecha(evento.target.value))}
            style={estiloInput}
          />
        </Campo>
        {pideMotivo && (
          <Campo
            etiqueta={
              leido?.generado_en
                ? "Motivo del cambio de fecha (obligatorio)"
                : "Motivo de la fecha indicada a mano (obligatorio: el PDF no tiene fecha)"
            }
          >
            <textarea
              value={motivo}
              maxLength={500}
              rows={2}
              onChange={(evento) => onMotivo(evento.target.value)}
              style={estiloInput}
            />
          </Campo>
        )}
        <Boton
          variante={vista ? "secundario" : "primario"}
          disabled={calculando || faltaFecha || faltaMotivo}
          onClick={onRecalcular}
        >
          {vista ? "Recalcular la vista previa" : "Generar la vista previa"}
        </Boton>
        {(faltaFecha || faltaMotivo) && (
          <p style={{ ...suave, marginTop: "0.3rem" }}>
            {faltaFecha ? "Indicá la fecha efectiva." : "Indicá el motivo."}
          </p>
        )}
      </div>
    </div>
  );
}

function ErrorConAccion({
  error,
  onVer,
  onRecalcular,
  onReintentar,
  onReintentarVista,
}: {
  error: ErrorInterpretado;
  onVer?: (codigo: string) => void;
  onRecalcular?: () => void;
  /** Reenviar la MISMA aplicación (solo errores de aplicar). */
  onReintentar?: () => void;
  /** Volver a calcular la vista previa (no aplica nada). */
  onReintentarVista?: () => void;
}) {
  return (
    <div role="alert" style={{ marginTop: "0.6rem" }}>
      <MensajeError mensaje={error.titulo} />
      <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.4rem", flexWrap: "wrap" }}>
        {error.accion === "ver_conciliacion" && error.conciliacion && onVer && (
          <Boton variante="secundario" onClick={() => onVer(error.conciliacion as string)}>
            Ver {error.conciliacion}
          </Boton>
        )}
        {error.accion === "recalcular" && onRecalcular && (
          <Boton onClick={onRecalcular}>Recalcular la vista previa</Boton>
        )}
        {error.accion === "reintentar_mismo_envio" && onReintentar && (
          <Boton onClick={onReintentar}>Reintentar (no duplica)</Boton>
        )}
        {(error.accion === "reintentar_vista" || error.accion === "reintentar_luego") &&
          onReintentarVista && (
            <Boton onClick={onReintentarVista}>Reintentar la vista previa</Boton>
          )}
      </div>
    </div>
  );
}

// --- Vista previa ------------------------------------------------------------------

function VistaPreviaConciliacion({
  vista,
  flujo,
  usuarioId,
  onDesactualizar,
  onRecalcular,
  onAplicar,
  onVerConciliacion,
}: {
  vista: VistaPrevia;
  flujo: EstadoFlujo;
  usuarioId: string;
  onDesactualizar: () => void;
  onRecalcular: () => void;
  onAplicar: (envio: EnvioAplicar, completo: boolean) => Promise<void>;
  onVerConciliacion: (codigo: string) => void;
}) {
  const { desactualizada, calculando } = flujo;
  if (vista.conciliacion_aplicada) {
    return (
      <Panel titulo="Vista previa">
        <ErrorConAccion
          error={{
            titulo: `Este PDF ya se aplicó en ${vista.conciliacion_aplicada}. No hay nada para conciliar.`,
            accion: "ver_conciliacion",
            conciliacion: vista.conciliacion_aplicada,
          }}
          onVer={onVerConciliacion}
        />
      </Panel>
    );
  }
  const indicadores = vista.indicadores as Indicadores;
  const ausencias = vista.ausencias as Ausencias;
  return (
    <>
      {desactualizada && (
        <div role="status" style={{ padding: "0.6rem 0.8rem", borderRadius: 6, border: `1px solid ${colores.alerta}`, background: "#fff8e6", fontSize: "0.85rem" }}>
          La vista previa quedó desactualizada (cambiaron la fecha, el motivo,
          las exclusiones o el inventario). Recalculala antes de aplicar.{" "}
          <Boton disabled={calculando} onClick={onRecalcular}>
            Recalcular la vista previa
          </Boton>
        </div>
      )}
      <Panel titulo={`Vista previa · corte ${fechaNegocio(vista.corte)}`}>
        {vista.corte_motivo && <p style={{ ...suave, marginBottom: "0.5rem" }}>Motivo de la fecha: {vista.corte_motivo}</p>}
        <TarjetasIndicadores indicadores={indicadores} />
        <BloqueAusencias ausencias={ausencias} />
      </Panel>
      {vista.excepciones.length > 0 && (
        <Excepciones
          excepciones={vista.excepciones}
          lineas={vista.lineas}
          usuarioId={usuarioId}
          onExclusion={onDesactualizar}
        />
      )}
      <Panel titulo="Detalle por producto">
        <TablaLineas lineas={vista.lineas} />
      </Panel>
      <ConfirmarAplicacion
        vista={vista}
        flujo={flujo}
        onAplicar={onAplicar}
        onRecalcular={onRecalcular}
        onVerConciliacion={onVerConciliacion}
      />
    </>
  );
}

function Indicador({ titulo, valor, detalle, tono }: { titulo: string; valor: string; detalle?: string; tono?: string }) {
  return (
    <div style={{ border: `1px solid ${colores.borde}`, borderRadius: 8, padding: "0.55rem 0.7rem", background: "#fff" }}>
      <div style={{ fontSize: "0.72rem", color: colores.suave }}>{titulo}</div>
      <div style={{ fontSize: "1.25rem", fontWeight: 700, color: tono ?? colores.texto }}>{valor}</div>
      {detalle && <div style={{ fontSize: "0.72rem", color: colores.suave }}>{detalle}</div>}
    </div>
  );
}

function TarjetasIndicadores({
  indicadores,
  cargaInicial = false,
  historico = false,
}: {
  indicadores: Indicadores;
  /** CONC-0000: la coincidencia es por construcción; sin porcentajes. */
  cargaInicial?: boolean;
  /** Ya aplicada: los textos van en pasado. */
  historico?: boolean;
}) {
  const sinAjustar = textoSinAjustar(indicadores);
  const pct = (valor: string | null) => (cargaInicial ? undefined : valor);
  const relevantes = indicadores.productos_relevantes;
  return (
    <>
      <div
        style={{
          display: "grid",
          gap: "0.5rem",
          gridTemplateColumns: "repeat(auto-fill, minmax(165px, 1fr))",
        }}
      >
        <Indicador titulo="Productos conciliados" valor={String(indicadores.productos_conciliados)} detalle={`${relevantes} con existencias o contados`} />
        <Indicador
          titulo="Sin diferencias"
          valor={String(indicadores.productos_sin_diferencias)}
          detalle={pct(indicadores.exactitud_por_producto) ? `${porcentajeTexto(indicadores.exactitud_por_producto)} de ${relevantes} relevantes` : undefined}
          tono={cargaInicial ? undefined : colores.ok}
        />
        <Indicador
          titulo="Con diferencias"
          valor={String(indicadores.productos_con_diferencias)}
          detalle={pct(indicadores.porcentaje_con_diferencias) ? `${porcentajeTexto(indicadores.porcentaje_con_diferencias)} de ${relevantes} relevantes` : undefined}
          tono={!cargaInicial && indicadores.productos_con_diferencias ? colores.alerta : colores.texto}
        />
        <Indicador
          titulo={cargaInicial ? "Exactitud" : "Exactitud por producto"}
          valor={cargaInicial ? "No aplica" : porcentajeTexto(indicadores.exactitud_por_producto)}
          detalle={
            cargaInicial
              ? "La carga inicial no mide exactitud"
              : `De lo conciliado. En unidades: ${porcentajeTexto(indicadores.exactitud_en_unidades)}`
          }
        />
        {!cargaInicial && indicadores.cobertura_por_producto !== undefined && (
          <Indicador
            titulo="Cobertura"
            valor={porcentajeTexto(indicadores.cobertura_por_producto)}
            detalle={`De los productos con existencias o contados, y los SKU sin producto. Unidades: ${porcentajeTexto(indicadores.cobertura_en_unidades)}`}
            tono={sinAjustar ? colores.alerta : colores.ok}
          />
        )}
        <Indicador
          titulo="Ajustes positivos"
          valor={String(indicadores.productos_con_ajuste_positivo)}
          detalle={`${unidadesConSigno(indicadores.unidades_ajuste_positivo, "+")} unidades ${historico ? "incorporadas" : "a incorporar"}`}
        />
        <Indicador
          titulo="Ajustes negativos"
          valor={String(indicadores.productos_con_ajuste_negativo)}
          detalle={`${unidadesConSigno(indicadores.unidades_ajuste_negativo, "−")} unidades ${historico ? "descontadas" : "a descontar"}`}
        />
        <Indicador titulo="Diferencia neta" valor={diferenciaTexto(indicadores.diferencia_neta)} detalle={`Absoluta: ${cantidadTexto(indicadores.diferencia_absoluta)} unidades`} />
        <Indicador titulo="Excluidas (servicios)" valor={String(indicadores.filas_excluidas)} detalle={`${cantidadTexto(indicadores.unidades_excluidas)} unidades no conciliadas`} />
        <Indicador
          titulo={cargaInicial ? "No incorporadas" : "Sin ajustar (excepciones)"}
          valor={String((indicadores.productos_en_excepcion ?? 0) + (indicadores.filas_pendientes ?? 0))}
          tono={sinAjustar ? colores.alerta : colores.ok}
          detalle={
            sinAjustar
              ? `${sinAjustar}; ${cantidadTexto(indicadores.unidades_pendientes)} unidades en esas filas`
              : "Ninguna"
          }
        />
      </div>
      {!cargaInicial && sinAjustar && (
        <p style={{ margin: "0.6rem 0 0", fontSize: "0.85rem", color: colores.alerta }}>
          La exactitud es solo de lo conciliado: {sinAjustar} {historico ? "quedaron" : "quedan"} afuera. Contando
          como incorrecto lo que quedó afuera, la exactitud es {porcentajeTexto(indicadores.exactitud_minima)}.
        </p>
      )}
      <p style={{ ...suave, marginTop: "0.5rem" }}>
        Valorización económica: todavía no disponible (no hay costos confiables; ABI-58).
        {cargaInicial
          ? " La carga inicial coincide con el recuento por construcción: no mide la exactitud de la operación."
          : ` La exactitud se mide sobre los ${relevantes} productos con existencias o contados: los que no tienen stock ni recuento (${indicadores.productos_sin_existencias}) no la inflan.`}
      </p>
    </>
  );
}

function BloqueAusencias({ ausencias }: { ausencias: Ausencias }) {
  return (
    <div
      style={{
        marginTop: "0.75rem",
        padding: "0.6rem 0.8rem",
        borderRadius: 8,
        border: `1px solid ${ausencias.productos_ausentes ? colores.alerta : colores.borde}`,
        background: ausencias.productos_ausentes ? "#fff8e6" : colores.fondo,
        fontSize: "0.85rem",
      }}
    >
      <strong>Quedarán en cero</strong>
      <ul style={{ margin: "0.35rem 0 0", paddingLeft: "1.1rem" }}>
        <li>
          {ausencias.productos_ausentes} producto(s) no figuran en el PDF y cuentan 0;{" "}
          {ausencias.ausentes_con_ajuste_negativo} reciben un ajuste negativo por la ausencia
          ({unidadesConSigno(ausencias.unidades_por_ausencia, "−")} unidades).
        </li>
        <li>{ausencias.productos_que_quedan_en_cero} producto(s) quedan con stock físico 0 por la conciliación.</li>
        <li>
          Ceros: {ausencias.ceros_explicitos} informados en el PDF y {ausencias.ceros_por_ausencia} por ausencia.
        </li>
        {(ausencias.ausentes_en_excepcion ?? 0) > 0 && (
          <li>
            Además, {ausencias.ausentes_en_excepcion} producto(s) que no figuran en el PDF <strong>no</strong> se
            llevan a cero: quedan en excepción.
          </li>
        )}
      </ul>
    </div>
  );
}

// --- Excepciones -------------------------------------------------------------------

function Excepciones({
  excepciones,
  lineas,
  usuarioId,
  onExclusion,
}: {
  excepciones: ExcepcionPlan[];
  lineas: LineaConciliacion[];
  usuarioId: string;
  onExclusion: () => void;
}) {
  const nombres = useMemo(() => {
    const mapa = new Map<string, string>();
    for (const l of lineas) if (l.producto_id && l.producto_nombre) mapa.set(l.producto_id, l.producto_nombre);
    return mapa;
  }, [lineas]);
  const { bloqueantes, localizadas } = separarExcepciones(excepciones);
  const lista = (items: ExcepcionPlan[]) => (
    <ul style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: "0.5rem" }}>
      {items.map((excepcion, i) => (
        <ItemExcepcion
          key={`${excepcion.codigo}-${excepcion.fila ?? ""}-${excepcion.producto ?? ""}-${i}`}
          excepcion={excepcion}
          nombre={excepcion.producto ? nombres.get(excepcion.producto) : undefined}
          usuarioId={usuarioId}
          onExclusion={onExclusion}
        />
      ))}
    </ul>
  );
  return (
    <>
      {bloqueantes.length > 0 && (
        <Panel titulo={`Impiden aplicar (${bloqueantes.length})`}>
          <p style={{ ...suave, marginBottom: "0.5rem" }}>
            Afectan a toda la conciliación: mientras haya alguna no se puede aplicar. Resolvelas y recalculá la
            vista previa.
          </p>
          {lista(bloqueantes)}
        </Panel>
      )}
      {localizadas.length > 0 && (
        <Panel titulo={`Quedan sin ajustar (${localizadas.length})`}>
          <p style={{ ...suave, marginBottom: "0.5rem" }}>
            No impiden aplicar: lo que nombran no se ajusta, queda registrado en el historial y se resuelve después.
            También podés resolverlas ahora y recalcular la vista previa.
          </p>
          <details open={localizadas.length <= 5}>
            <summary style={{ cursor: "pointer", fontSize: "0.85rem", marginBottom: "0.4rem" }}>Ver el detalle</summary>
            {lista(localizadas)}
          </details>
        </Panel>
      )}
    </>
  );
}

function ItemExcepcion({
  excepcion,
  nombre,
  usuarioId,
  onExclusion,
}: {
  excepcion: ExcepcionPlan;
  nombre?: string;
  usuarioId: string;
  onExclusion: () => void;
}) {
  const descripcion = describirExcepcion(excepcion.codigo);
  const [reservas, setReservas] = useState<ReservaVigente[] | null>(null);
  const [excluyendo, setExcluyendo] = useState(false);
  const [motivo, setMotivo] = useState("");
  const [estado, setEstado] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const color = excepcion.bloqueante ? colores.error : colores.alerta;
  return (
    <li style={{ border: `1px solid ${color}`, borderRadius: 8, padding: "0.5rem 0.7rem", background: excepcion.bloqueante ? "#fff5f5" : "#fff8e6", fontSize: "0.85rem" }}>
      <div style={{ display: "flex", gap: "0.5rem", alignItems: "baseline", flexWrap: "wrap" }}>
        <Etiqueta color={color}>{descripcion.titulo}</Etiqueta>
        {excepcion.sku && <code>{excepcion.sku}</code>}
        {excepcion.fila && <span style={{ color: colores.suave }}>fila {excepcion.fila} del PDF</span>}
        {excepcion.producto && (
          <span style={{ color: colores.suave }}>
            {excepcion.producto}
            {nombre ? ` · ${nombre}` : ""}
          </span>
        )}
      </div>
      <p style={{ margin: "0.3rem 0 0" }}>{excepcion.mensaje}</p>
      <p style={{ margin: "0.2rem 0 0", color: colores.suave }}>{excepcion.sugerencia}</p>
      <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.4rem", flexWrap: "wrap" }}>
        {descripcion.resolver && (
          <a href={descripcion.resolver.hash} className="rt-btn">
            {descripcion.resolver.texto}
          </a>
        )}
        {descripcion.fecha && (
          <Boton
            variante="secundario"
            onClick={() => {
              const campo = document.getElementById("fecha-efectiva-conciliacion");
              campo?.scrollIntoView({ block: "center" });
              campo?.focus();
            }}
          >
            Revisar la fecha del recuento
          </Boton>
        )}
        {descripcion.reservas && excepcion.producto && reservas === null && (
          <Boton
            variante="secundario"
            disabled={ocupado}
            onClick={async () => {
              setOcupado(true);
              try {
                const detalle = await obtenerInsumo(excepcion.producto as string);
                setReservas(detalle.reservas);
              } catch (fallo) {
                setEstado(mensajeDe(fallo));
              } finally {
                setOcupado(false);
              }
            }}
          >
            Ver las reservas
          </Boton>
        )}
        {descripcion.excluible && excepcion.sku && !excluyendo && (
          <Boton variante="secundario" onClick={() => setExcluyendo(true)}>
            Es un servicio: excluir el SKU…
          </Boton>
        )}
      </div>
      {reservas !== null && (
        <div style={{ marginTop: "0.4rem" }}>
          {reservas.length === 0 ? (
            <p style={suave}>No tiene reservas vigentes ahora: recalculá la vista previa.</p>
          ) : (
            <ul style={{ margin: 0, paddingLeft: "1.1rem" }}>
              {reservas.map((r) => (
                <li key={r.movimiento_id}>
                  <a href={`#/ordenes/${encodeURIComponent(r.orden_id)}`}>{r.orden_id}</a> · {r.detalle_id} ·{" "}
                  {cantidadTexto(r.cantidad)} reservada(s)
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {excluyendo && excepcion.sku && (
        <div style={{ marginTop: "0.5rem", maxWidth: 480 }}>
          <p style={{ ...suave, marginBottom: "0.3rem" }}>
            Solo para servicios: el SKU queda en el registro de exclusiones
            (auditado) y no se concilia. Un producto se da de alta en Productos.
          </p>
          <Campo etiqueta={`Motivo de la exclusión de ${excepcion.sku}`}>
            <input value={motivo} maxLength={500} onChange={(e) => setMotivo(e.target.value)} style={estiloInput} />
          </Campo>
          <div style={{ display: "flex", gap: "0.5rem" }}>
            <Boton
              disabled={ocupado || !motivo.trim()}
              onClick={async () => {
                setOcupado(true);
                try {
                  await api.crearExclusion(usuarioId, excepcion.sku as string, motivo.trim());
                  setEstado(`${excepcion.sku} quedó excluido. Recalculá la vista previa.`);
                  setExcluyendo(false);
                  onExclusion();
                } catch (fallo) {
                  setEstado(mensajeDe(fallo));
                } finally {
                  setOcupado(false);
                }
              }}
            >
              Excluir el SKU
            </Boton>
            <Boton variante="secundario" onClick={() => setExcluyendo(false)}>
              Cancelar
            </Boton>
          </div>
        </div>
      )}
      {estado && <p role="status" style={{ margin: "0.4rem 0 0", color: colores.texto }}>{estado}</p>}
    </li>
  );
}

// --- Tabla de detalle ---------------------------------------------------------------

const COLUMNAS: readonly { id: Orden["columna"]; texto: string; derecha?: boolean; ayuda?: string }[] = [
  { id: "sku", texto: "SKU" },
  { id: "nombre", texto: "Producto" },
  { id: "categoria", texto: "Clase › categoría" },
  { id: "teorico", texto: "Teórico al corte", derecha: true, ayuda: "Stock del sistema al corte: físico actual − movimientos posteriores" },
  { id: "contada", texto: "Contado", derecha: true },
  { id: "posteriores", texto: "Posteriores", derecha: true, ayuda: "Efecto de los movimientos registrados después del corte (se respetan)" },
  { id: "fisico", texto: "Físico actual", derecha: true },
  { id: "reservado", texto: "Reservado", derecha: true },
  { id: "diferencia", texto: "Diferencia", derecha: true },
  { id: "porcentaje", texto: "Dif. %", derecha: true, ayuda: "Diferencia sobre el teórico; «—» sin stock teórico" },
  { id: "final", texto: "Físico final", derecha: true, ayuda: "Contado + posteriores" },
  { id: "estado", texto: "Estado" },
];

const COLOR_MARCA: Record<Marca, string> = {
  CERO_INFORMADO: "#1d4ed8",
  CERO_POR_AUSENCIA: colores.alerta,
  EXCLUIDA: colores.suave,
  EXCEPCION: colores.alerta,
  CREADO_DESPUES: "#7c3aed",
  INACTIVO: colores.suave,
  LOTE: colores.suave,
};

const POR_PAGINA = 100;

export function TablaLineas({ lineas }: { lineas: LineaConciliacion[] }) {
  const [vistaRapida, setVistaRapida] = useState<VistaRapida>("todos");
  const [filtro, setFiltro] = useState<FiltroLineas>({});
  const [orden, setOrden] = useState<Orden>(ORDEN_INICIAL);
  const [abierta, setAbierta] = useState<number | null>(null);
  const [limite, setLimite] = useState(POR_PAGINA);
  const conteos = useMemo(() => conteosPorVista(lineas), [lineas]);
  const opciones = useMemo(() => opcionesDeFiltro(lineas), [lineas]);
  const visibles = useMemo(
    () => ordenarLineas(filtrarLineas(lineas, vistaRapida, filtro), orden),
    [lineas, vistaRapida, filtro, orden],
  );
  useEffect(() => setLimite(POR_PAGINA), [vistaRapida, filtro, orden]);
  const selector = (clave: keyof FiltroLineas, etiqueta: string, valores: string[]) => (
    <label style={{ fontSize: "0.75rem", color: colores.suave }}>
      {etiqueta}
      <select
        value={filtro[clave] ?? ""}
        onChange={(e) => setFiltro({ ...filtro, [clave]: e.target.value || undefined })}
        style={{ ...estiloInput, width: "auto", display: "block" }}
      >
        <option value="">Todas</option>
        {valores.map((v) => (
          <option key={v} value={v}>
            {v}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <div>
      <div role="group" aria-label="Vistas rápidas" style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap", marginBottom: "0.6rem" }}>
        {VISTAS_RAPIDAS.map(([valor, texto]) => (
          <button
            key={valor}
            type="button"
            aria-pressed={vistaRapida === valor}
            onClick={() => setVistaRapida(valor)}
            style={{
              padding: "0.3rem 0.65rem",
              borderRadius: 999,
              border: `1px solid ${colores.borde}`,
              background: vistaRapida === valor ? colores.acento : "transparent",
              color: vistaRapida === valor ? "#fff" : colores.texto,
              cursor: "pointer",
              fontSize: "0.8rem",
            }}
          >
            {texto} ({conteos[valor]})
          </button>
        ))}
      </div>
      <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap", alignItems: "flex-end", marginBottom: "0.6rem" }}>
        <label style={{ flex: "1 1 220px", fontSize: "0.75rem", color: colores.suave }}>
          Buscar SKU o nombre
          <input
            value={filtro.texto ?? ""}
            onChange={(e) => setFiltro({ ...filtro, texto: e.target.value })}
            placeholder="Ej.: BAT, pantalla"
            style={estiloInput}
          />
        </label>
        {selector("clase", "Clase", opciones.clases)}
        {selector("categoria", "Categoría", opciones.categorias)}
        {selector("marca", "Marca", opciones.marcas)}
      </div>
      <Leyenda />
      <p style={{ ...suave, margin: "0.4rem 0" }}>
        {visibles.length} de {lineas.length} línea(s). Tocá una fila para ver el detalle.
      </p>
      <div style={{ overflowX: "auto" }}>
        <table style={{ width: "100%", minWidth: 1000, borderCollapse: "collapse", fontSize: "0.8rem" }}>
          <thead>
            <tr style={{ textAlign: "left", color: colores.suave }}>
              {COLUMNAS.map((c) => (
                <th
                  key={c.id}
                  style={c.derecha ? derecha : celda}
                  title={c.ayuda}
                  aria-sort={orden.columna === c.id ? (orden.ascendente ? "ascending" : "descending") : undefined}
                >
                  <button
                    type="button"
                    onClick={() => setOrden(cambiarOrden(orden, c.id))}
                    style={{ border: 0, background: "transparent", padding: 0, color: "inherit", font: "inherit", cursor: "pointer", fontWeight: 600 }}
                  >
                    {c.texto}
                    {orden.columna === c.id ? (orden.ascendente ? " ▲" : " ▼") : ""}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visibles.slice(0, limite).map((linea) => (
              <FilaLinea
                key={linea.numero}
                linea={linea}
                abierta={abierta === linea.numero}
                onAbrir={() => setAbierta(abierta === linea.numero ? null : linea.numero)}
              />
            ))}
          </tbody>
        </table>
      </div>
      {visibles.length > limite && (
        <div style={{ marginTop: "0.5rem" }}>
          <Boton variante="secundario" onClick={() => setLimite(limite + POR_PAGINA)}>
            Mostrar {Math.min(POR_PAGINA, visibles.length - limite)} más
          </Boton>
        </div>
      )}
    </div>
  );
}

function Leyenda() {
  const marcas: Marca[] = ["CERO_INFORMADO", "CERO_POR_AUSENCIA", "EXCLUIDA", "EXCEPCION", "CREADO_DESPUES"];
  return (
    <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", fontSize: "0.75rem", color: colores.suave, alignItems: "center" }}>
      Referencias:
      {marcas.map((m) => (
        <span key={m} title={AYUDA_MARCA[m]}>
          <Etiqueta color={COLOR_MARCA[m]}>{TEXTO_MARCA[m]}</Etiqueta>
        </span>
      ))}
    </div>
  );
}

function FilaLinea({ linea, abierta, onAbrir }: { linea: LineaConciliacion; abierta: boolean; onAbrir: () => void }) {
  const marcas = marcasDe(linea);
  const excluida = linea.estado === "EXCLUIDA";
  const d = Number(linea.diferencia ?? 0);
  const colorDiferencia = d > 0 ? colores.ok : d < 0 ? colores.error : colores.texto;
  return (
    <>
      <tr
        onClick={onAbrir}
        style={{
          borderTop: `1px solid ${colores.borde}`,
          cursor: "pointer",
          background: marcas.includes("EXCEPCION") ? "#fff8e6" : excluida ? colores.fondo : undefined,
          color: excluida ? colores.suave : undefined,
        }}
      >
        <td style={{ ...celda, fontFamily: "ui-monospace, monospace", whiteSpace: "nowrap" }}>
          <button
            type="button"
            aria-expanded={abierta}
            aria-label={`Detalle de ${linea.producto_codigo ?? linea.sku_archivo ?? "la línea"}`}
            onClick={(evento) => {
              evento.stopPropagation();
              onAbrir();
            }}
            style={{ border: 0, background: "transparent", padding: 0, font: "inherit", color: "inherit", cursor: "pointer" }}
          >
            {abierta ? "▾" : "▸"} {linea.producto_codigo ?? linea.sku_archivo ?? "—"}
          </button>
        </td>
        <td style={celda}>
          {linea.producto_nombre ?? linea.nombre_archivo ?? "—"}
          {marcas.length > 0 && (
            <div style={{ display: "flex", gap: "0.25rem", flexWrap: "wrap", marginTop: "0.15rem" }}>
              {marcas.map((m) => (
                <span key={m} title={AYUDA_MARCA[m]}>
                  <Etiqueta color={COLOR_MARCA[m]}>{TEXTO_MARCA[m]}</Etiqueta>
                </span>
              ))}
            </div>
          )}
        </td>
        <td style={{ ...celda, fontSize: "0.78rem" }}>{linea.producto_id === null ? "—" : jerarquia(linea) ?? "Sin clasificar"}</td>
        <td style={derecha}>{cantidadTexto(linea.teorico_al_corte)}</td>
        <td style={{ ...derecha, fontWeight: 600 }}>
          {cantidadTexto(linea.contada)}
        </td>
        <td style={derecha}>{linea.movimientos_posteriores === null ? "—" : diferenciaTexto(linea.movimientos_posteriores)}</td>
        <td style={derecha}>{cantidadTexto(linea.fisico_antes)}</td>
        <td style={derecha}>{cantidadTexto(linea.reservado)}</td>
        <td
          style={{ ...derecha, fontWeight: 700, color: linea.estado === "EXCEPCION" ? colores.suave : colorDiferencia }}
          title={linea.estado === "EXCEPCION" ? "Informativa: no se aplica" : undefined}
        >{excluida ? "—" : diferenciaTexto(linea.diferencia)}</td>
        <td style={{ ...derecha, color: colorDiferencia }} title={linea.diferencia_porcentual === null && d ? "Sin stock teórico" : undefined}>
          {excluida ? "—" : porcentajeTexto(linea.diferencia_porcentual)}
        </td>
        <td style={{ ...derecha, fontWeight: 600 }}>
          {linea.estado === "EXCEPCION" ? <span style={{ ...suave, fontWeight: 400 }}>Sin ajuste</span> : cantidadTexto(linea.fisico_despues)}
        </td>
        <td style={celda}>{TEXTO_ESTADO[linea.estado]}</td>
      </tr>
      {abierta && (
        <tr>
          <td colSpan={COLUMNAS.length} style={{ padding: "0.4rem 0.6rem 0.7rem", background: colores.fondo, fontSize: "0.8rem" }}>
            <DetalleLinea linea={linea} />
          </td>
        </tr>
      )}
    </>
  );
}

function DetalleLinea({ linea }: { linea: LineaConciliacion }) {
  const filas: [string, string | null][] = [
    ["Producto", linea.producto_id ? `${linea.producto_id} · ${linea.producto_codigo ?? ""}` : null],
    ["Clasificación", jerarquia(linea)],
    ["Marca fabricante", linea.marca_fabricante],
    ["En el PDF", linea.presente_en_archivo ? `fila ${linea.fila_archivo}: «${linea.sku_archivo}» ${linea.nombre_archivo ?? ""} (${linea.categoria_archivo ?? "—"})` : linea.estado === "EXCEPCION" ? (linea.cero_por_ausencia ? "No figura; no se lleva a cero" : "Sin una fila que lo identifique") : "No figura: cuenta 0 al corte"],
    ["Disponible antes", cantidadTexto(linea.disponible_antes)],
    ["Control", linea.control === "SIN_LOTE" || !linea.control ? null : linea.control],
    ["Activo", linea.activo === null ? null : linea.activo ? "Sí" : "No"],
    ["Exclusión", linea.exclusion_sku ? `${linea.exclusion_sku}: ${linea.exclusion_motivo ?? ""}` : null],
    ["Por qué no se ajusta", (linea.excepciones ?? []).map((c, i) => `${describirExcepcion(c).titulo}: ${linea.motivos?.[i] ?? ""}`).join(" ") || null],
    ["Movimientos", (linea.movimientos ?? linea.movimientos_vinculados ?? []).join(", ") || null],
  ];
  return (
    <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "auto 1fr", gap: "0.15rem 0.8rem" }}>
      {filas
        .filter((f): f is [string, string] => f[1] !== null && f[1] !== "")
        .map(([t, v]) => (
          <div key={t} style={{ display: "contents" }}>
            <dt style={{ color: colores.suave }}>{t}</dt>
            <dd style={{ margin: 0 }}>{v}</dd>
          </div>
        ))}
    </dl>
  );
}

// --- Confirmación y aplicación ---------------------------------------------------------

function ConfirmarAplicacion({
  vista,
  flujo,
  onAplicar,
  onRecalcular,
  onVerConciliacion,
}: {
  vista: VistaPrevia;
  flujo: EstadoFlujo;
  onAplicar: (envio: EnvioAplicar, completo: boolean) => Promise<void>;
  onRecalcular: () => void;
  onVerConciliacion: (codigo: string) => void;
}) {
  const { aplicando } = flujo;
  const bloqueada = !flujo.aplicable || flujo.desactualizada;
  const error = flujo.aplicando ? null : flujo.errorAplicar;
  const [completo, setCompleto] = useState(false);
  const [confirmo, setConfirmo] = useState(false);
  // Doble clic: el primer clic deshabilita el botón y este candado corta el
  // segundo aunque llegue antes de que React vuelva a dibujar.
  const enviando = useRef(false);
  const indicadores = vista.indicadores as Indicadores;
  const ausentes = negativosPorAusencia(vista.lineas);
  const sinAjustar = textoSinAjustar(indicadores);
  useEffect(() => {
    setCompleto(false);
    setConfirmo(false);
  }, [vista.huella]);
  // QA etapa 4, F1: ni un envío ni un reintento sin las dos
  // confirmaciones, con excepciones o con la vista previa desactualizada
  // (reglas en `flujoConciliacion.ts`).
  const confirmaciones = { recuentoCompleto: completo, operacion: confirmo };
  const listo = puedeAplicar(flujo, confirmaciones);
  const enviar = async (reintento: boolean) => {
    const envio = envioParaAplicar(flujo, confirmaciones, reintento);
    if (enviando.current || envio === null) return;
    enviando.current = true;
    try {
      await onAplicar(envio, completo);
    } finally {
      enviando.current = false;
    }
  };
  return (
    <Panel titulo="Confirmar y aplicar">
      {!vista.aplicable ? (
        <p role="alert" style={{ margin: 0, color: colores.error, fontSize: "0.9rem" }}>
          No se puede aplicar: hay algo que afecta a toda la conciliación. Resolvelo y recalculá la vista previa.
        </p>
      ) : (
        <>
          <p style={{ margin: "0 0 0.4rem", fontSize: "0.9rem" }}>
            Se aplicarán todos los ajustes válidos, en una sola operación: {indicadores.productos_con_ajuste_positivo} ajuste(s)
            positivo(s) ({unidadesConSigno(indicadores.unidades_ajuste_positivo, "+")}) y{" "}
            {indicadores.productos_con_ajuste_negativo} negativo(s) ({unidadesConSigno(indicadores.unidades_ajuste_negativo, "−")}).
            Las reservas no cambian. No se pueden elegir ajustes sueltos.
          </p>
          {sinAjustar && (
            <p role="status" style={{ margin: "0 0 0.5rem", fontSize: "0.9rem", color: colores.alerta }}>
              <strong>{sinAjustar} quedan sin ajustar</strong>, por excepciones. Se registran en el historial para
              resolverlas después; su stock no cambia.
            </p>
          )}
          {ausentes.length > 0 && (
            <details open style={{ marginBottom: "0.5rem", fontSize: "0.85rem" }}>
              <summary style={{ color: colores.alerta, fontWeight: 600 }}>
                {ausentes.length} producto(s) recibirán un ajuste negativo por no figurar en el PDF
              </summary>
              <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem", maxHeight: 200, overflowY: "auto" }}>
                {ausentes.map((l) => (
                  <li key={l.numero}>
                    <code>{l.producto_codigo}</code> {l.producto_nombre}: {cantidadTexto(l.teorico_al_corte)} → 0 al corte
                    ({diferenciaTexto(l.diferencia)})
                  </li>
                ))}
              </ul>
            </details>
          )}
          <label style={{ display: "flex", gap: "0.45rem", alignItems: "flex-start", fontSize: "0.88rem", marginBottom: "0.35rem" }}>
            <input type="checkbox" checked={completo} disabled={bloqueada || aplicando} onChange={(e) => setCompleto(e.target.checked)} />
            <span>
              El PDF es el <strong>recuento completo del inventario</strong>, sin filtros ni exclusiones parciales.
              Lo que no figura cuenta 0, salvo lo que quedó en excepción.
            </span>
          </label>
          <label style={{ display: "flex", gap: "0.45rem", alignItems: "flex-start", fontSize: "0.88rem", marginBottom: "0.6rem" }}>
            <input type="checkbox" checked={confirmo} disabled={bloqueada || aplicando} onChange={(e) => setConfirmo(e.target.checked)} />
            <span>Revisé el impacto y confirmo aplicar la conciliación. No se puede deshacer.</span>
          </label>
          <Boton disabled={!listo} onClick={() => void enviar(false)}>
            {aplicando ? "Aplicando…" : "Aplicar la conciliación"}
          </Boton>
          {aplicando && (
            <p role="status" style={{ ...suave, marginTop: "0.4rem" }}>
              Aplicando la conciliación: el backend revalida el plan y registra los ajustes. No cierres la pantalla.
            </p>
          )}
        </>
      )}
      {error && (
        <ErrorConAccion
          error={error}
          onVer={onVerConciliacion}
          onRecalcular={onRecalcular}
          onReintentar={
            reintentoOfrecido(flujo, confirmaciones) === "aplicacion"
              ? () => void enviar(true)
              : undefined
          }
        />
      )}
    </Panel>
  );
}

// --- Resultado ---------------------------------------------------------------------------

function ResultadoConciliacion({
  resultado,
  aplicada,
  onVer,
  onOtra,
}: {
  resultado: ConciliacionAplicada;
  aplicada: ResumenConciliacion | null;
  onVer: () => void;
  onOtra: () => void;
}) {
  const i = resultado.indicadores;
  return (
    <Panel titulo={`Conciliación ${resultado.codigo} aplicada`}>
      <p role="status" style={{ margin: "0 0 0.6rem", color: colores.ok, fontSize: "0.95rem" }}>
        Se registraron {resultado.movimientos} ajuste(s) de stock en una sola operación.
      </p>
      {textoSinAjustar(i) && (
        <p style={{ margin: "0 0 0.6rem", color: colores.alerta, fontSize: "0.9rem" }}>
          {textoSinAjustar(i)} quedaron sin ajustar: están en el detalle histórico, en «Sin ajustar (excepciones)», con
          su motivo.
        </p>
      )}
      <dl style={{ margin: "0 0 0.75rem", fontSize: "0.85rem", display: "grid", gridTemplateColumns: "auto 1fr", gap: "0.2rem 0.8rem" }}>
        <dt style={{ color: colores.suave }}>Código</dt>
        <dd style={{ margin: 0 }}>{resultado.codigo}</dd>
        <dt style={{ color: colores.suave }}>Fecha efectiva</dt>
        <dd style={{ margin: 0 }}>{fechaNegocio(resultado.corte)}</dd>
        <dt style={{ color: colores.suave }}>Aplicada</dt>
        <dd style={{ margin: 0 }}>{aplicada ? fechaNegocio(aplicada.aplicada_en) : "—"}</dd>
        <dt style={{ color: colores.suave }}>Responsable</dt>
        <dd style={{ margin: 0 }}>{aplicada ? aplicada.usuario_nombre : "—"}</dd>
        <dt style={{ color: colores.suave }}>Productos ajustados</dt>
        <dd style={{ margin: 0 }}>{i.productos_con_diferencias}</dd>
        <dt style={{ color: colores.suave }}>Unidades</dt>
        <dd style={{ margin: 0 }}>
          {unidadesConSigno(i.unidades_ajuste_positivo, "+")} incorporadas · {unidadesConSigno(i.unidades_ajuste_negativo, "−")} descontadas
        </dd>
      </dl>
      <p style={{ ...suave, marginBottom: "0.5rem" }}>
        Indicadores de exactitud del recuento, medidos antes de ajustar (no se recalculan con el stock corregido):
      </p>
      <TarjetasIndicadores indicadores={i} historico />
      <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.75rem", flexWrap: "wrap" }}>
        <Boton onClick={onVer}>Ver el detalle histórico y los movimientos</Boton>
        <Boton variante="secundario" onClick={onOtra}>
          Otra conciliación
        </Boton>
      </div>
    </Panel>
  );
}

// --- Historial ----------------------------------------------------------------------------

function useCarga<T>(cargar: () => Promise<T>): [T | null, string | null, () => void] {
  const [datos, setDatos] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [vuelta, setVuelta] = useState(0);
  useEffect(() => {
    let vigente = true;
    setError(null);
    cargar()
      .then((d) => vigente && setDatos(d))
      .catch((fallo) => vigente && setError(mensajeDe(fallo)));
    return () => {
      vigente = false;
    };
  }, [cargar, vuelta]);
  return [datos, error, () => setVuelta((n) => n + 1)];
}

function HistorialConciliaciones({ usuarioId, onAbrir }: { usuarioId: string; onAbrir: (codigo: string) => void }) {
  const cargar = useCallback(() => api.listarConciliaciones(usuarioId), [usuarioId]);
  const [lista, error] = useCarga(cargar);
  return (
    <Panel titulo="Historial de conciliaciones">
      {error && <MensajeError mensaje={error} />}
      {lista === null && !error && <p style={suave}>Cargando…</p>}
      {lista !== null && lista.length === 0 && <p style={suave}>Todavía no hay conciliaciones aplicadas.</p>}
      {lista !== null && lista.length > 0 && (
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", minWidth: 900, borderCollapse: "collapse", fontSize: "0.84rem" }}>
            <thead>
              <tr style={{ textAlign: "left", color: colores.suave }}>
                <th style={celda}>Código</th>
                <th style={celda}>Fecha efectiva</th>
                <th style={celda}>Aplicada</th>
                <th style={celda}>Usuario</th>
                <th style={derecha}>Productos conciliados</th>
                <th style={derecha}>Con diferencias</th>
                <th style={derecha}>Exactitud</th>
                <th style={derecha}>Ajustes (unidades)</th>
              </tr>
            </thead>
            <tbody>
              {lista.map((r) => {
                const inicial = esCargaInicial(r);
                const exactitud = exactitudMostrable(r);
                return (
                  <tr key={r.codigo} style={{ borderTop: `1px solid ${colores.borde}` }}>
                    <td style={celda}>
                      <button
                        type="button"
                        onClick={() => onAbrir(r.codigo)}
                        style={{ border: 0, background: "transparent", padding: 0, color: colores.acento, cursor: "pointer", fontFamily: "ui-monospace, monospace", textDecoration: "underline" }}
                      >
                        {r.codigo}
                      </button>{" "}
                      {inicial && <Etiqueta color="#7c3aed">Carga inicial</Etiqueta>}
                    </td>
                    <td style={celda}>{fechaNegocio(r.corte)}</td>
                    <td style={celda}>{fechaNegocio(r.aplicada_en)}</td>
                    <td style={celda}>{r.usuario_nombre}</td>
                    <td style={derecha}>{r.indicadores?.productos_conciliados ?? "—"}</td>
                    <td style={derecha}>{inicial ? "—" : r.indicadores?.productos_con_diferencias ?? "—"}</td>
                    <td style={derecha} title={inicial ? "La carga inicial coincide por construcción: no mide exactitud" : undefined}>
                      {inicial ? "No aplica" : porcentajeTexto(exactitud)}
                    </td>
                    <td style={derecha}>
                      {inicial
                        ? `${r.movimientos} ingresos vinculados`
                        : `${unidadesConSigno(r.indicadores?.unidades_ajuste_positivo ?? null, "+")} / ${unidadesConSigno(r.indicadores?.unidades_ajuste_negativo ?? null, "−")}`}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

function DetalleHistorico({ usuarioId, codigo, onVolver }: { usuarioId: string; codigo: string; onVolver: () => void }) {
  const cargar = useCallback(() => api.obtenerConciliacion(codigo, usuarioId), [codigo, usuarioId]);
  const [detalle, error] = useCarga<DetalleConciliacion>(cargar);
  const [movimientos, setMovimientos] = useState<MovimientoConciliacion[] | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [descargando, setDescargando] = useState(false);
  if (error) {
    return (
      <Panel titulo={codigo}>
        <MensajeError mensaje={error} />
        <div style={{ marginTop: "0.6rem" }}>
          <Boton variante="secundario" onClick={onVolver}>
            Volver al historial
          </Boton>
        </div>
      </Panel>
    );
  }
  if (!detalle) return <Panel titulo={codigo}><p style={suave}>Cargando…</p></Panel>;
  const inicial = esCargaInicial(detalle);
  return (
    <>
      <Panel titulo={`${detalle.codigo}${inicial ? " · Carga inicial" : ""}`}>
        {inicial && (
          <p style={{ margin: "0 0 0.6rem", padding: "0.5rem 0.7rem", borderRadius: 6, background: "#f5f3ff", border: "1px solid #7c3aed", fontSize: "0.85rem" }}>
            Registro de la carga inicial del inventario: vincula los ingresos
            iniciales al recuento, sin crear movimientos. Que coincidan es por
            construcción; no mide la exactitud de la operación.
          </p>
        )}
        <dl style={{ margin: "0 0 0.75rem", fontSize: "0.85rem", display: "grid", gridTemplateColumns: "auto 1fr", gap: "0.2rem 0.8rem" }}>
          <dt style={{ color: colores.suave }}>Fecha efectiva</dt>
          <dd style={{ margin: 0 }}>{fechaNegocio(detalle.corte)}{detalle.corte_motivo ? ` · motivo: ${detalle.corte_motivo}` : ""}</dd>
          <dt style={{ color: colores.suave }}>Generado el (PDF)</dt>
          <dd style={{ margin: 0 }}>{detalle.generado_en ? fechaNegocio(detalle.generado_en) : "El PDF no tenía fecha"}</dd>
          <dt style={{ color: colores.suave }}>Aplicada</dt>
          <dd style={{ margin: 0 }}>{fechaNegocio(detalle.aplicada_en)} por {detalle.usuario_nombre}</dd>
          <dt style={{ color: colores.suave }}>Archivo</dt>
          <dd style={{ margin: 0 }}>
            {detalle.archivo_nombre} · {detalle.archivo_paginas} página(s) · {detalle.filas_archivo} filas ·{" "}
            {cantidadTexto(detalle.unidades_archivo)} unidades
          </dd>
        </dl>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.75rem" }}>
          <Boton
            variante="secundario"
            disabled={descargando}
            onClick={async () => {
              setDescargando(true);
              setAviso(null);
              try {
                const pdf = await api.documentoDeConciliacion(detalle.codigo, usuarioId);
                const url = URL.createObjectURL(pdf);
                const enlace = document.createElement("a");
                enlace.href = url;
                enlace.download = detalle.archivo_nombre || `${detalle.codigo}.pdf`;
                enlace.click();
                URL.revokeObjectURL(url);
              } catch (fallo) {
                setAviso(
                  fallo instanceof ApiError && fallo.codigo === "DOCUMENTO_ALTERADO"
                    ? interpretar(fallo).titulo
                    : mensajeDe(fallo),
                );
              } finally {
                setDescargando(false);
              }
            }}
          >
            Descargar el PDF original
          </Boton>
          <Boton
            variante="secundario"
            onClick={async () => {
              try {
                setMovimientos(await api.movimientosDeConciliacion(detalle.codigo, usuarioId));
              } catch (fallo) {
                setAviso(mensajeDe(fallo));
              }
            }}
          >
            {inicial ? "Ver los ingresos vinculados" : "Ver los movimientos generados"}
          </Boton>
          <Boton variante="secundario" onClick={onVolver}>
            Volver al historial
          </Boton>
        </div>
        {aviso && <MensajeError mensaje={aviso} />}
        <TarjetasIndicadores indicadores={detalle.indicadores} cargaInicial={inicial} historico />
        {inicial && textoSinAjustar(detalle.indicadores) && (
          <p style={{ margin: "0.6rem 0 0", fontSize: "0.85rem", color: colores.alerta }}>
            {textoSinAjustar(detalle.indicadores)} no se incorporaron a la carga inicial (
            {cantidadTexto(detalle.indicadores.unidades_pendientes)} unidades): no tenían un producto. Están en el
            detalle, en «Sin ajustar (excepciones)».
          </p>
        )}
        {detalle.indicadores.ausencias && !inicial && <BloqueAusencias ausencias={detalle.indicadores.ausencias} />}
      </Panel>
      {movimientos && (
        <Panel titulo={`Movimientos (${movimientos.length})`}>
          <TablaMovimientos movimientos={movimientos} lineas={detalle.detalle} />
        </Panel>
      )}
      <Panel titulo="Snapshot por producto (valores al momento de la conciliación)">
        <TablaLineas lineas={detalle.detalle} />
      </Panel>
    </>
  );
}

function TablaMovimientos({
  movimientos,
  lineas,
}: {
  movimientos: MovimientoConciliacion[];
  lineas: LineaConciliacion[];
}) {
  if (movimientos.length === 0) return <p style={suave}>Sin movimientos: no hubo diferencias.</p>;
  // El producto tal como figura en el snapshot (no en el catálogo actual).
  const porNumero = new Map(lineas.map((l) => [l.numero, l]));
  return (
    <div style={{ overflowX: "auto" }}>
      <table style={{ width: "100%", minWidth: 760, borderCollapse: "collapse", fontSize: "0.82rem" }}>
        <thead>
          <tr style={{ textAlign: "left", color: colores.suave }}>
            <th style={celda}>Movimiento</th>
            <th style={celda}>Producto</th>
            <th style={celda}>Tipo</th>
            <th style={derecha}>Cantidad</th>
            <th style={derecha}>Físico</th>
            <th style={derecha}>Reservado</th>
            <th style={celda}>Referencia</th>
            <th style={celda}>Registrado</th>
          </tr>
        </thead>
        <tbody>
          {movimientos.map((m) => (
            <tr key={m.codigo} style={{ borderTop: `1px solid ${colores.borde}` }}>
              <td style={{ ...celda, fontFamily: "ui-monospace, monospace" }}>{m.codigo}</td>
              <td style={celda}>
                <code>{porNumero.get(m.linea)?.producto_codigo ?? m.producto_id}</code>{" "}
                {porNumero.get(m.linea)?.producto_nombre ?? ""}
              </td>
              <td style={celda}>{m.tipo}</td>
              <td style={derecha}>{cantidadTexto(m.cantidad)}</td>
              <td style={derecha}>
                {cantidadTexto(m.fisico_anterior)} → {cantidadTexto(m.fisico_resultante)}
              </td>
              <td style={derecha}>{cantidadTexto(m.reservado)}</td>
              <td style={celda}>{m.referencia ?? "—"}</td>
              <td style={celda}>{fechaNegocio(m.registrado_en)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// --- Exclusiones ----------------------------------------------------------------------------

function Exclusiones({ usuarioId }: { usuarioId: string }) {
  const cargar = useCallback(() => api.listarExclusiones(usuarioId), [usuarioId]);
  const [lista, error, recargar] = useCarga<ExclusionInventario[]>(cargar);
  const [sku, setSku] = useState("");
  const [motivo, setMotivo] = useState("");
  const [aviso, setAviso] = useState<string | null>(null);
  const [falla, setFalla] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const operar = async (operacion: () => Promise<string>): Promise<boolean> => {
    setOcupado(true);
    setAviso(null);
    setFalla(null);
    try {
      setAviso(await operacion());
      recargar();
      return true;
    } catch (fallo) {
      setFalla(mensajeDe(fallo));
      return false;
    } finally {
      setOcupado(false);
    }
  };
  return (
    <Panel titulo="Exclusiones conocidas (servicios)">
      <p style={{ ...suave, marginBottom: "0.6rem" }}>
        SKU del recuento que no son inventario (servicios): no se concilian. No
        se puede excluir el SKU de un producto. Una exclusión no se borra: se
        desactiva. Cada cambio queda auditado. Una conciliación ya aplicada
        conserva la exclusión y el motivo con que se aplicó.
      </p>
      <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap", alignItems: "flex-end" }}>
        <label style={{ fontSize: "0.75rem", color: colores.suave, flex: "0 1 200px" }}>
          SKU
          <input value={sku} maxLength={120} onChange={(e) => setSku(e.target.value)} style={estiloInput} />
        </label>
        <label style={{ fontSize: "0.75rem", color: colores.suave, flex: "1 1 280px" }}>
          Motivo
          <input value={motivo} maxLength={500} onChange={(e) => setMotivo(e.target.value)} style={estiloInput} />
        </label>
        <Boton
          disabled={ocupado || !sku.trim() || !motivo.trim()}
          onClick={() =>
            void operar(async () => {
              const creada = await api.crearExclusion(usuarioId, sku.trim(), motivo.trim());
              setSku("");
              setMotivo("");
              return `${creada.sku} quedó excluido.`;
            })
          }
        >
          Agregar exclusión
        </Boton>
      </div>
      {aviso && <p role="status" style={{ margin: "0.5rem 0 0", color: colores.ok, fontSize: "0.85rem" }}>{aviso}</p>}
      {(falla || error) && <MensajeError mensaje={(falla ?? error) as string} />}
      {lista && lista.length === 0 && <p style={{ ...suave, marginTop: "0.6rem" }}>No hay exclusiones.</p>}
      {lista && lista.length > 0 && (
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.84rem", marginTop: "0.75rem" }}>
          <thead>
            <tr style={{ textAlign: "left", color: colores.suave }}>
              <th style={celda}>SKU</th>
              <th style={celda}>Motivo</th>
              <th style={celda}>Estado</th>
              <th style={celda}>Alta</th>
              <th style={celda} />
            </tr>
          </thead>
          <tbody>
            {lista.map((e) => (
              <FilaExclusion
                key={e.id}
                exclusion={e}
                ocupado={ocupado}
                onCambiar={(cambios, texto) =>
                  operar(async () => {
                    await api.modificarExclusion(usuarioId, e.id, cambios);
                    return texto;
                  })
                }
              />
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}

function FilaExclusion({
  exclusion,
  ocupado,
  onCambiar,
}: {
  exclusion: ExclusionInventario;
  ocupado: boolean;
  onCambiar: (cambios: { motivo?: string; activo?: boolean }, texto: string) => Promise<boolean>;
}) {
  const [editando, setEditando] = useState(false);
  const [motivo, setMotivo] = useState(exclusion.motivo);
  return (
    <tr style={{ borderTop: `1px solid ${colores.borde}`, color: exclusion.activo ? undefined : colores.suave }}>
      <td style={{ ...celda, fontFamily: "ui-monospace, monospace" }}>{exclusion.sku}</td>
      <td style={celda}>
        {editando ? (
          <input value={motivo} maxLength={500} onChange={(e) => setMotivo(e.target.value)} style={estiloInput} />
        ) : (
          exclusion.motivo
        )}
      </td>
      <td style={celda}>
        <Etiqueta color={exclusion.activo ? colores.ok : colores.suave}>{exclusion.activo ? "Activa" : "Inactiva"}</Etiqueta>
      </td>
      <td style={celda}>
        {fechaNegocio(exclusion.creado_en)} · {exclusion.creado_por}
      </td>
      <td style={{ ...celda, whiteSpace: "nowrap" }}>
        {editando ? (
          <>
            <Boton
              disabled={ocupado || !motivo.trim()}
              onClick={async () => {
                if (await onCambiar({ motivo: motivo.trim() }, `Motivo de ${exclusion.sku} actualizado.`)) {
                  setEditando(false);
                }
              }}
            >
              Guardar
            </Boton>{" "}
            <Boton variante="secundario" onClick={() => setEditando(false)}>
              Cancelar
            </Boton>
          </>
        ) : (
          <>
            <Boton variante="secundario" disabled={ocupado} onClick={() => setEditando(true)}>
              Editar motivo
            </Boton>{" "}
            <Boton
              variante="secundario"
              disabled={ocupado}
              onClick={() =>
                void onCambiar(
                  { activo: !exclusion.activo },
                  `${exclusion.sku} ${exclusion.activo ? "desactivada" : "reactivada"}.`,
                )
              }
            >
              {exclusion.activo ? "Desactivar" : "Reactivar"}
            </Boton>
          </>
        )}
      </td>
    </tr>
  );
}
