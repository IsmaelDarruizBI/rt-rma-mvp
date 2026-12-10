/**
 * Requisitos de insumo de un trabajo y su pieza elegida (DEC-AJ-14, D-14.4).
 *
 * - `RequisitosTrabajo`: cada requisito del Tipo (categoría y cantidad) con
 *   la pieza elegida o «Pendiente de elegir», sus marcas y, con
 *   PIEZA_ELEGIR, «Elegir pieza» o «Sustituir».
 * - `VentanaElegirPieza`: lee las piezas que la API ofrece para el
 *   requisito (ya filtradas por compatibilidad), muestra su disponible y
 *   pide el motivo cuando corresponde.
 *
 * - DEC-AJ-86: las piezas de la categoría incompatibles con el modelo se
 *   ofrecen al final, marcadas, y exigen motivo; «Agregar otro repuesto»
 *   busca en todo el catálogo (primero los configurados) y agrega uno al
 *   trabajo, también en curso; «Quitar» lo saca si no se consumió. Es uso
 *   interno: no cambia el precio ni pide otra autorización del cliente.
 *
 * La lógica está en `piezas.ts`; la API valida todo de nuevo.
 */

import { useEffect, useState } from "react";

import { buscarRepuestos, type RepuestoCatalogo } from "../../api/entrega2";
import { opcionesDePieza } from "../../api/ordenes";
import { FormularioModal, mensajeDe } from "../../components/FormularioModal";
import { SelectorInsumo, useClasificacionInsumos } from "../../components/SelectorInsumo";
import { Boton, Campo, Etiqueta, colores, estiloInput, fechaCorta } from "../../components/ui";
import type { Detalle, OpcionesPieza, RequisitoInsumoDetalle } from "../../types/api";
import { etiquetaInsumo } from "../inventario/clasificacion";
import {
  type AccionPieza,
  MOTIVO_PIEZA_MAXIMO,
  type PedidoPieza,
  type PedidoRepuesto,
  TEXTO_INCOMPATIBLE,
  type TonoMarca,
  accionDePieza,
  alcanza,
  compatibilidadDeRepuesto,
  esAdicional,
  etiquetaPiezaElegida,
  exigeMotivo,
  marcasDeRequisito,
  ordenarOpciones,
  ordenarRepuestos,
  pedidoDePieza,
  pedidoDeRepuesto,
  puedeAgregarRepuesto,
  puedeQuitarRepuesto,
  requisitosDe,
  textoCantidad,
  textoDisponible,
} from "./piezas";

const AVISO_USO_INTERNO =
  "Uso interno del taller: no cambia el precio del trabajo ni pide una nueva autorización del cliente.";

const COLOR_DE_TONO: Record<TonoMarca, string> = {
  alerta: colores.alerta,
  ok: colores.ok,
  suave: colores.suave,
  acento: colores.acento,
  error: colores.error,
};

interface PropsRequisitos {
  ordenId: string;
  detalle: Detalle;
  puedeElegir: boolean;
  ocupado: boolean;
  nombreUsuario: (usuarioId: string | null) => string;
  /** Sin él, solo se muestra (no se ofrece elegir). */
  onElegir?: (detalleId: string, pedido: PedidoPieza) => Promise<void>;
  /** DEC-AJ-86: sin ellos no se ofrece agregar ni quitar repuestos. */
  onAgregarRepuesto?: (detalleId: string, pedido: PedidoRepuesto) => Promise<void>;
  onQuitarRepuesto?: (detalleId: string, adicional: string) => Promise<void>;
}

/**
 * Sin requisitos (o con un backend anterior) no dibuja nada, salvo que se
 * pueda agregar otro repuesto (DEC-AJ-86).
 */
export function RequisitosTrabajo(props: PropsRequisitos) {
  const agrega =
    Boolean(props.onAgregarRepuesto) &&
    puedeAgregarRepuesto(props.detalle.estado, props.puedeElegir);
  if (requisitosDe(props.detalle).length === 0 && !agrega) return null;
  return <ListaRequisitos {...props} />;
}

function ListaRequisitos({
  ordenId,
  detalle,
  puedeElegir,
  ocupado,
  nombreUsuario,
  onElegir,
  onAgregarRepuesto,
  onQuitarRepuesto,
}: PropsRequisitos) {
  const clasificacion = useClasificacionInsumos();
  const [abierta, setAbierta] = useState<{
    requisito: RequisitoInsumoDetalle;
    accion: AccionPieza;
  } | null>(null);
  const [agregando, setAgregando] = useState(false);
  const [quitando, setQuitando] = useState<RequisitoInsumoDetalle | null>(null);
  const requisitos = requisitosDe(detalle);
  const agrega = Boolean(onAgregarRepuesto) && puedeAgregarRepuesto(detalle.estado, puedeElegir);
  return (
    <div style={{ fontSize: "0.8rem", color: colores.suave, marginTop: "0.15rem" }}>
      {requisitos.length > 0 && "Piezas por categoría:"}
      <ul style={{ margin: "0.15rem 0 0", paddingLeft: "1.1rem" }}>
        {requisitos.map((requisito) => {
          const accion = onElegir
            ? accionDePieza(detalle.estado, requisito, puedeElegir)
            : null;
          return (
            <li
              key={requisito.requisito_id}
              style={{ marginBottom: "0.2rem", overflowWrap: "anywhere" }}
            >
              {esAdicional(requisito) ? "Repuesto agregado" : requisito.categoria_nombre} ×{" "}
              {textoCantidad(requisito.cantidad)}:{" "}
              {requisito.estado === "ELEGIDA" && (
                <strong style={{ color: colores.texto }}>
                  {etiquetaPiezaElegida(requisito, (insumo) =>
                    etiquetaInsumo(insumo, clasificacion),
                  )}
                </strong>
              )}{" "}
              <span style={{ display: "inline-flex", flexWrap: "wrap", gap: "0.25rem" }}>
                {marcasDeRequisito(requisito).map((marca) => (
                  <Etiqueta key={marca.texto} color={COLOR_DE_TONO[marca.tono]}>
                    {marca.texto}
                  </Etiqueta>
                ))}
              </span>
              {accion && (
                <>
                  {" "}
                  <Boton
                    variante="secundario"
                    disabled={ocupado}
                    onClick={() => setAbierta({ requisito, accion })}
                  >
                    {accion === "ELEGIR" ? "Elegir pieza" : "Sustituir"}
                  </Boton>
                </>
              )}
              {onQuitarRepuesto &&
                puedeQuitarRepuesto(detalle.estado, requisito, puedeElegir) && (
                  <>
                    {" "}
                    <Boton
                      variante="secundario"
                      disabled={ocupado}
                      onClick={() => setQuitando(requisito)}
                    >
                      Quitar
                    </Boton>
                  </>
                )}
              {requisito.estado === "ELEGIDA" &&
                requisito.causa !== "AUTOMATICA" &&
                requisito.elegida_por && (
                  <span style={{ display: "block" }}>
                    {requisito.causa === "SUSTITUCION" ? "Sustituida" : "Elegida"} por{" "}
                    {nombreUsuario(requisito.elegida_por)}
                    {requisito.elegida_en ? ` el ${fechaCorta(requisito.elegida_en)}` : ""}
                    {requisito.motivo ? ` · ${requisito.motivo}` : ""}
                  </span>
                )}
            </li>
          );
        })}
      </ul>
      {agrega && (
        <div style={{ marginTop: "0.25rem" }}>
          <Boton variante="secundario" disabled={ocupado} onClick={() => setAgregando(true)}>
            Agregar otro repuesto
          </Boton>
        </div>
      )}
      {agregando && onAgregarRepuesto && (
        <VentanaAgregarRepuesto
          ordenId={ordenId}
          detalle={detalle}
          onCerrar={() => setAgregando(false)}
          onConfirmar={(pedido) => onAgregarRepuesto(detalle.id, pedido)}
        />
      )}
      {quitando?.adicional && onQuitarRepuesto && (
        <FormularioModal
          titulo="Quitar el repuesto agregado"
          textoConfirmar="Quitar el repuesto"
          listo
          onCerrar={() => setQuitando(null)}
          onConfirmar={() => onQuitarRepuesto(detalle.id, quitando.adicional as string)}
        >
          <p style={{ margin: "0 0 0.6rem", fontSize: "0.85rem" }}>
            Se quita <strong>{etiquetaPiezaElegida(quitando)}</strong> del trabajo
            {quitando.reservada ? " y se libera su reserva" : ""}. El historial lo conserva.
          </p>
        </FormularioModal>
      )}
      {abierta && onElegir && (
        <VentanaElegirPieza
          ordenId={ordenId}
          detalle={detalle}
          requisito={abierta.requisito}
          accion={abierta.accion}
          onCerrar={() => setAbierta(null)}
          onConfirmar={(pedido) => onElegir(detalle.id, pedido)}
        />
      )}
    </div>
  );
}

export function VentanaElegirPieza({
  ordenId,
  detalle,
  requisito,
  accion,
  onCerrar,
  onConfirmar,
}: {
  ordenId: string;
  detalle: Detalle;
  requisito: RequisitoInsumoDetalle;
  accion: AccionPieza;
  onCerrar: () => void;
  onConfirmar: (pedido: PedidoPieza) => Promise<void>;
}) {
  const clasificacion = useClasificacionInsumos();
  const [datos, setDatos] = useState<OpcionesPieza | null>(null);
  const [errorCarga, setErrorCarga] = useState<string | null>(null);
  const [insumoId, setInsumoId] = useState("");
  const [motivo, setMotivo] = useState("");

  useEffect(() => {
    let vigente = true;
    opcionesDePieza(ordenId, detalle.id, requisito.requisito_id)
      .then((leidas) => {
        if (vigente) setDatos(leidas);
      })
      .catch((causa: unknown) => {
        if (vigente) setErrorCarga(mensajeDe(causa));
      });
    return () => {
      vigente = false;
    };
  }, [ordenId, detalle.id, requisito.requisito_id]);

  // DEC-AJ-86: las incompatibles con el modelo, al final.
  const opciones = ordenarOpciones(datos?.opciones ?? []);
  const opcion = opciones.find((candidata) => candidata.id === insumoId) ?? null;
  const cantidad = datos?.cantidad ?? requisito.cantidad;
  const { pedido, error } = pedidoDePieza(requisito, opciones, insumoId, motivo);
  const pideMotivo = exigeMotivo(requisito, opcion);
  const categoria = datos?.categoria_nombre ?? requisito.categoria_nombre;

  return (
    <FormularioModal
      amplio
      titulo={`${accion === "ELEGIR" ? "Elegir pieza" : "Sustituir la pieza"} · ${categoria}`}
      textoConfirmar={accion === "ELEGIR" ? "Elegir la pieza" : "Sustituir la pieza"}
      listo={pedido !== null}
      onCerrar={onCerrar}
      onConfirmar={() => (pedido ? onConfirmar(pedido) : Promise.resolve())}
    >
      <p style={{ margin: "0 0 0.6rem", fontSize: "0.85rem" }}>
        {detalle.tipo_reparacion_nombre}: hace falta {textoCantidad(cantidad)} de {categoria}.
      </p>
      {accion === "SUSTITUIR" && (
        <p style={{ margin: "0 0 0.6rem", fontSize: "0.85rem" }}>
          Pieza actual: <strong>{etiquetaPiezaElegida(requisito)}</strong>.{" "}
          {requisito.reservada
            ? "Está reservada: al sustituirla se libera esa reserva y se reserva la nueva en la misma operación. Si la nueva no tiene disponible, no cambia nada."
            : "Todavía no se reservó: solo cambia la elección."}
        </p>
      )}
      {errorCarga && (
        <p role="alert" style={{ margin: "0 0 0.6rem", color: colores.error, fontSize: "0.85rem" }}>
          {errorCarga}
        </p>
      )}
      {!datos && !errorCarga && (
        <p role="status" style={{ margin: "0 0 0.6rem", color: colores.suave, fontSize: "0.85rem" }}>
          Buscando las piezas que se pueden elegir…
        </p>
      )}
      {datos?.compatibilidad_no_verificada && (
        <p
          role="note"
          style={{
            margin: "0 0 0.6rem",
            padding: "0.5rem",
            border: `1px solid ${colores.alerta}`,
            borderRadius: 6,
            fontSize: "0.85rem",
          }}
        >
          El equipo no tiene un modelo técnico y no hay piezas universales de esta categoría:
          se ofrecen todas las de la categoría. La que elijas queda marcada «Compatibilidad no
          verificada» y exige el motivo.
        </p>
      )}
      {datos && opciones.length === 0 && (
        <p style={{ margin: "0 0 0.6rem", fontSize: "0.85rem", color: colores.alerta }}>
          No hay piezas de {categoria} que se puedan elegir para este equipo. Hace falta dar
          de alta o comprar una compatible.
        </p>
      )}
      {opciones.length > 0 && (
        <SelectorInsumo
          insumos={opciones}
          clasificacion={clasificacion}
          valor={insumoId}
          onCambiar={setInsumoId}
          etiqueta="Pieza"
          opcionVacia="Elegir la pieza…"
          sufijo={(candidata) =>
            [
              textoDisponible(candidata),
              candidata.elegida ? "elegida ahora" : null,
              candidata.compatibilidad_no_verificada ? "sin verificar" : null,
              candidata.fuera_de_compatibilidad ? TEXTO_INCOMPATIBLE : null,
            ]
              .filter(Boolean)
              .join(" · ")
          }
        />
      )}
      {opcion && (
        <p
          style={{
            margin: "0 0 0.6rem",
            fontSize: "0.85rem",
            color: alcanza(opcion, cantidad) ? colores.suave : colores.alerta,
          }}
        >
          Pieza elegida en el formulario: {textoDisponible(opcion)}
          {alcanza(opcion, cantidad)
            ? "."
            : ` (hace falta ${textoCantidad(cantidad)}): ${
                detalle.estado === "EN_PROGRESO"
                  ? "no se puede reservar ahora."
                  : "se puede elegir igual, pero no alcanza para reservarla al iniciar."
              }`}
        </p>
      )}
      {opcion?.fuera_de_compatibilidad && (
        <p
          role="note"
          style={{ margin: "0 0 0.6rem", fontSize: "0.85rem", color: colores.alerta }}
        >
          {TEXTO_INCOMPATIBLE}: no figura como compatible. Se puede usar igual, indicando el
          motivo.
        </p>
      )}
      <Campo etiqueta={pideMotivo ? "Motivo (obligatorio)" : "Motivo (opcional)"}>
        <textarea
          value={motivo}
          maxLength={MOTIVO_PIEZA_MAXIMO}
          rows={2}
          onChange={(evento) => setMotivo(evento.target.value)}
          style={{ ...estiloInput, resize: "vertical" }}
        />
      </Campo>
      {error && (
        <p style={{ margin: "0 0 0.6rem", color: colores.error, fontSize: "0.85rem" }}>{error}</p>
      )}
    </FormularioModal>
  );
}

/**
 * DEC-AJ-86: «Agregar otro repuesto». Busca en el catálogo de repuestos
 * (primero los configurados para el trabajo, después los compatibles con
 * el modelo y al final el resto). Uno incompatible exige el motivo. Con el
 * trabajo en curso se reserva en la misma operación; sin disponible, la
 * API lo rechaza y no cambia nada.
 */
export function VentanaAgregarRepuesto({
  ordenId,
  detalle,
  onCerrar,
  onConfirmar,
}: {
  ordenId: string;
  detalle: Detalle;
  onCerrar: () => void;
  onConfirmar: (pedido: PedidoRepuesto) => Promise<void>;
}) {
  const [texto, setTexto] = useState("");
  const [buscado, setBuscado] = useState<string | null>(null);
  const [resultados, setResultados] = useState<RepuestoCatalogo[] | null>(null);
  const [errorCarga, setErrorCarga] = useState<string | null>(null);
  const [elegido, setElegido] = useState<RepuestoCatalogo | null>(null);
  const [cantidad, setCantidad] = useState("1");
  const [motivo, setMotivo] = useState("");

  useEffect(() => {
    if (buscado === null) return;
    let vigente = true;
    setResultados(null);
    setErrorCarga(null);
    buscarRepuestos(ordenId, detalle.id, buscado)
      .then((leidos) => {
        if (vigente) setResultados(ordenarRepuestos(leidos));
      })
      .catch((causa: unknown) => {
        if (vigente) setErrorCarga(mensajeDe(causa));
      });
    return () => {
      vigente = false;
    };
  }, [ordenId, detalle.id, buscado]);

  // Al abrir: los configurados y compatibles, sin texto.
  useEffect(() => setBuscado(""), []);

  const yaAgregados = requisitosDe(detalle)
    .filter((requisito) => esAdicional(requisito) && requisito.insumo_id)
    .map((requisito) => requisito.insumo_id as string);
  const { pedido, error } = pedidoDeRepuesto(elegido, cantidad, motivo, yaAgregados);
  const incompatible = elegido !== null && !elegido.compatible_con_modelo;

  return (
    <FormularioModal
      amplio
      titulo={`Agregar otro repuesto · ${detalle.tipo_reparacion_nombre}`}
      textoConfirmar="Agregar el repuesto"
      listo={pedido !== null}
      onCerrar={onCerrar}
      onConfirmar={() => (pedido ? onConfirmar(pedido) : Promise.resolve())}
    >
      <p style={{ margin: "0 0 0.6rem", fontSize: "0.85rem", color: colores.suave }}>
        {AVISO_USO_INTERNO}
        {detalle.estado === "EN_PROGRESO"
          ? " Con el trabajo en curso, el repuesto se reserva al agregarlo."
          : " Se reserva al iniciar el trabajo, como los demás."}
      </p>
      <Campo etiqueta="Buscar por código o nombre">
        <span style={{ display: "flex", gap: "0.4rem" }}>
          <input
            value={texto}
            onChange={(evento) => setTexto(evento.target.value)}
            onKeyDown={(evento) => {
              if (evento.key === "Enter") {
                evento.preventDefault();
                setBuscado(texto.trim());
              }
            }}
            style={estiloInput}
          />
          <Boton variante="secundario" onClick={() => setBuscado(texto.trim())}>
            Buscar
          </Boton>
        </span>
      </Campo>
      {errorCarga && (
        <p role="alert" style={{ margin: "0 0 0.6rem", color: colores.error, fontSize: "0.85rem" }}>
          {errorCarga}
        </p>
      )}
      {resultados === null && !errorCarga && (
        <p role="status" style={{ margin: "0 0 0.6rem", color: colores.suave, fontSize: "0.85rem" }}>
          Buscando repuestos…
        </p>
      )}
      {resultados?.length === 0 && (
        <p style={{ margin: "0 0 0.6rem", fontSize: "0.85rem", color: colores.alerta }}>
          No hay repuestos que coincidan.
        </p>
      )}
      {resultados && resultados.length > 0 && (
        <ul
          style={{
            margin: "0 0 0.6rem",
            padding: 0,
            listStyle: "none",
            maxHeight: "16rem",
            overflowY: "auto",
            fontSize: "0.85rem",
          }}
        >
          {resultados.map((repuesto) => {
            const marca = compatibilidadDeRepuesto(repuesto);
            return (
              <li key={repuesto.id} style={{ padding: "0.2rem 0" }}>
                <label style={{ display: "flex", gap: "0.4rem", alignItems: "baseline" }}>
                  <input
                    type="radio"
                    name="repuesto-adicional"
                    checked={elegido?.id === repuesto.id}
                    onChange={() => setElegido(repuesto)}
                  />
                  <span style={{ overflowWrap: "anywhere" }}>
                    {repuesto.codigo} · {repuesto.nombre} · {textoDisponible(repuesto)}{" "}
                    <Etiqueta color={COLOR_DE_TONO[marca.tono]}>{marca.texto}</Etiqueta>
                  </span>
                </label>
              </li>
            );
          })}
        </ul>
      )}
      {elegido && (
        <Campo etiqueta="Cantidad">
          <input
            value={cantidad}
            inputMode="decimal"
            onChange={(evento) => setCantidad(evento.target.value)}
            style={estiloInput}
          />
        </Campo>
      )}
      {incompatible && (
        <p role="note" style={{ margin: "0 0 0.6rem", fontSize: "0.85rem", color: colores.alerta }}>
          {TEXTO_INCOMPATIBLE}: se puede usar igual, indicando el motivo.
        </p>
      )}
      <Campo etiqueta={incompatible ? "Motivo (obligatorio)" : "Motivo (opcional)"}>
        <textarea
          value={motivo}
          maxLength={MOTIVO_PIEZA_MAXIMO}
          rows={2}
          onChange={(evento) => setMotivo(evento.target.value)}
          style={{ ...estiloInput, resize: "vertical" }}
        />
      </Campo>
      {error && (
        <p style={{ margin: "0 0 0.6rem", color: colores.error, fontSize: "0.85rem" }}>{error}</p>
      )}
    </FormularioModal>
  );
}
