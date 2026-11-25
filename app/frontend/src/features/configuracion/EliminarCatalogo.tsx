/**
 * Eliminar una fila de un catálogo (VAL-11, DEC-AJ-22), compartido por
 * todas las secciones administrables.
 *
 * 1. Pregunta a la API qué referencia la fila (sus relaciones).
 * 2. Sin relaciones: pide confirmar («Se elimina definitivamente…») y la
 *    elimina.
 * 3. Con relaciones: explica por qué no se elimina (cantidad y qué) y
 *    ofrece desactivarla, si sigue vigente y el usuario puede.
 * Si la API rechaza la eliminación con CATALOGO_CON_RELACIONES (algo se
 * relacionó entre la consulta y el borrado), se muestra su motivo y se
 * ofrece desactivar igual. Nunca en cascada ni de a muchas.
 */

import { type ReactNode, useEffect, useState } from "react";

import * as api from "../../api/configuracion";
import { mensajeDe } from "../../components/FormularioModal";
import { Modal } from "../../components/Modal";
import { Boton, colores } from "../../components/ui";
import {
  type DecisionEliminar,
  type OperacionesPermitidas,
  type SegmentoCatalogo,
  decidirEliminacion,
  esErrorConRelaciones,
} from "./catalogos";

export interface FilaAEliminar {
  segmento: SegmentoCatalogo;
  codigo: string;
  nombre: string;
  activo: boolean;
}

export function VentanaEliminar({
  actorId,
  fila,
  puedeDesactivar,
  onDesactivar,
  onEliminado,
  onCerrar,
}: {
  actorId: string;
  fila: FilaAEliminar;
  puedeDesactivar: boolean;
  /**
   * El guardado de la vigencia de la sección (con su propio cuerpo). Si
   * falla, tiene que rechazar: el error se muestra en la ventana.
   */
  onDesactivar: () => Promise<unknown>;
  onEliminado: (codigo: string) => void;
  onCerrar: () => void;
}) {
  const [decision, setDecision] = useState<DecisionEliminar | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);

  const { segmento, codigo, nombre, activo } = fila;
  useEffect(() => {
    let vigente = true;
    api
      .relacionesDeCatalogo(segmento, codigo)
      .then((relaciones) => {
        if (vigente) setDecision(decidirEliminacion(relaciones, { nombre, activo, puedeDesactivar }));
      })
      .catch((causa: unknown) => vigente && setError(mensajeDe(causa)));
    return () => {
      vigente = false;
    };
  }, [segmento, codigo, nombre, activo, puedeDesactivar]);

  const ejecutar = async (accion: () => Promise<void>) => {
    setOcupado(true);
    setError(null);
    try {
      await accion();
    } catch (causa) {
      if (esErrorConRelaciones(causa)) {
        setDecision({
          tipo: "impedido",
          mensaje: mensajeDe(causa),
          motivos: [],
          ofrecerDesactivar: fila.activo && puedeDesactivar,
        });
      } else {
        setError(mensajeDe(causa));
      }
    } finally {
      setOcupado(false);
    }
  };

  const eliminarFila = () =>
    ejecutar(async () => {
      await api.eliminarDeCatalogo(actorId, fila.segmento, fila.codigo);
      onEliminado(fila.codigo);
      onCerrar();
    });

  const desactivar = () =>
    ejecutar(async () => {
      await onDesactivar();
      onCerrar();
    });

  return (
    <Modal titulo={`Eliminar ${fila.codigo}`} onCerrar={() => !ocupado && onCerrar()}>
      {!decision && !error && <p role="status">Revisando si tiene relaciones o historial…</p>}
      {decision?.tipo === "confirmar" && (
        <p style={{ margin: "0 0 0.8rem" }}>
          {decision.mensaje} Solo se puede porque no tiene relaciones ni historial.
        </p>
      )}
      {decision?.tipo === "impedido" && (
        <div role="alert" style={{ margin: "0 0 0.8rem" }}>
          <p style={{ margin: "0 0 0.4rem" }}>{decision.mensaje}</p>
          {decision.motivos.length > 0 && (
            <ul style={{ margin: 0, paddingLeft: "1.1rem", fontSize: "0.85rem" }}>
              {decision.motivos.map((motivo) => (
                <li key={motivo}>{motivo}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {error && (
        <p role="alert" style={{ color: colores.error, fontSize: "0.85rem", margin: "0 0 0.6rem" }}>
          {error}
        </p>
      )}
      <div style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end", flexWrap: "wrap" }}>
        <Boton variante="secundario" disabled={ocupado} onClick={onCerrar}>
          {decision?.tipo === "confirmar" ? "Cancelar" : "Cerrar"}
        </Boton>
        {decision?.tipo === "confirmar" && (
          <Boton disabled={ocupado} onClick={() => void eliminarFila()}>
            {ocupado ? "Eliminando…" : "Eliminar definitivamente"}
          </Boton>
        )}
        {decision?.tipo === "impedido" && decision.ofrecerDesactivar && (
          <Boton disabled={ocupado} onClick={() => void desactivar()}>
            {ocupado ? "Desactivando…" : "Desactivar"}
          </Boton>
        )}
      </div>
    </Modal>
  );
}

/** El botón «Eliminar» de una fila, con su ventana. */
export function BotonEliminar({
  actorId,
  fila,
  puedeDesactivar,
  disabled,
  onDesactivar,
  onEliminado,
}: {
  actorId: string;
  fila: FilaAEliminar;
  puedeDesactivar: boolean;
  disabled?: boolean;
  onDesactivar: () => Promise<unknown>;
  onEliminado: (codigo: string) => void;
}) {
  const [abierta, setAbierta] = useState(false);
  return (
    <>
      <Boton variante="secundario" disabled={disabled} onClick={() => setAbierta(true)}>
        Eliminar
      </Boton>
      {abierta && (
        <VentanaEliminar
          actorId={actorId}
          fila={fila}
          puedeDesactivar={puedeDesactivar}
          onDesactivar={onDesactivar}
          onEliminado={onEliminado}
          onCerrar={() => setAbierta(false)}
        />
      )}
    </>
  );
}

/**
 * Las acciones de una fila de catálogo, cada una con su permiso: Editar
 * (EDITAR), Desactivar o Reactivar (DESACTIVAR) y Eliminar (ELIMINAR). Sin
 * `editable` (modo JSON) no se ofrece ninguna.
 */
export function AccionesCatalogo({
  actorId,
  fila,
  permitidas,
  editable,
  ocupado,
  eliminable = true,
  onEditar,
  onVigencia,
  onEliminado,
  ejecutar,
  children,
}: {
  actorId: string;
  fila: FilaAEliminar;
  permitidas: OperacionesPermitidas;
  editable: boolean;
  ocupado: boolean;
  /** false: la fila no se elimina nunca (por ejemplo, un código reservado). */
  eliminable?: boolean;
  onEditar?: () => void;
  /** Guarda la vigencia y actualiza la pantalla; si falla, rechaza. */
  onVigencia: (activo: boolean) => Promise<unknown>;
  onEliminado: (codigo: string) => void;
  /** El `ejecutar` de `useComando` de la sección (error y aviso). */
  ejecutar: <T>(accion: () => Promise<T>, exito: string) => Promise<T | undefined>;
  /** Otras acciones de la sección, antes de las comunes. */
  children?: ReactNode;
}) {
  if (!editable) return <>{children}</>;
  return (
    <span style={{ display: "inline-flex", gap: "0.3rem", flexWrap: "wrap" }}>
      {children}
      {permitidas.editar && onEditar && (
        <Boton variante="secundario" disabled={ocupado} onClick={onEditar}>
          Editar
        </Boton>
      )}
      {permitidas.desactivar && (
        <Boton
          variante="secundario"
          disabled={ocupado}
          onClick={() =>
            void ejecutar(
              () => onVigencia(!fila.activo),
              fila.activo ? `Se desactivó ${fila.codigo}.` : `Se reactivó ${fila.codigo}.`,
            )
          }
        >
          {fila.activo ? "Desactivar" : "Reactivar"}
        </Boton>
      )}
      {permitidas.eliminar && eliminable && (
        <BotonEliminar
          actorId={actorId}
          fila={fila}
          puedeDesactivar={permitidas.desactivar}
          disabled={ocupado}
          onDesactivar={() => onVigencia(false)}
          onEliminado={onEliminado}
        />
      )}
    </span>
  );
}

/** La columna «Vigente» de los listados: el estado, sin acción. */
export function TextoVigente({ activo }: { activo: boolean }) {
  return activo ? <span>Sí</span> : <span style={{ color: colores.alerta }}>No</span>;
}
