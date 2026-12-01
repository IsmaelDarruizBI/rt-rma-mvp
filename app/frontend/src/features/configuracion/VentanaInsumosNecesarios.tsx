/**
 * «Repuestos necesarios» de un Tipo de reparación (DEC-AJ-14, D-14.4): solo
 * requisitos por categoría de Repuestos (categoría y cantidad). El repuesto
 * concreto se elige en cada trabajo, según compatibilidad y disponibilidad.
 * Los repuestos específicos (un SKU fijo por Tipo) se retiraron de la
 * configuración el 01/12/2026: los que un Tipo ya tenía se muestran de solo
 * lectura y se envían sin cambios. Solo Repuestos (DEC-AJ-54). Se edita con
 * TIPO_REPARACION_EDITAR (VAL-11); sin él, o en el modo JSON, de solo lectura.
 *
 * Se guarda el conjunto completo (un requisito quitado queda inactivo). Las
 * Órdenes ya cargadas no cambian: un trabajo con la pieza elegida sigue con
 * su elección.
 *
 * Las reglas están en `insumosNecesarios.ts`; la API las vuelve a validar.
 */

import { useState } from "react";

import * as api from "../../api/configuracion";
import type { InsumosNecesariosAdmin } from "../../api/configuracion";
import { FormularioModal } from "../../components/FormularioModal";
import { useClasificacionInsumos } from "../../components/SelectorInsumo";
import { Boton, colores, estiloInput } from "../../components/ui";
import type { TipoReparacion, Usuario } from "../../types/api";
import { etiquetaInsumo, opcionesCategoria } from "../inventario/clasificacion";
import {
  type EditorInsumosNecesarios,
  type PrevistoDeTipo,
  type RequisitoDeTipo,
  categoriasDeRepuestos,
  editorInicial,
  moverLinea,
  requisitosDelTipo,
  validarInsumosNecesarios,
} from "./insumosNecesarios";

const celda = { padding: "0.2rem 0.4rem", verticalAlign: "middle" } as const;

export function VentanaInsumosNecesarios({
  actor,
  tipo,
  datos,
  editable,
  onCerrar,
  onGuardado,
}: {
  actor: Usuario;
  tipo: TipoReparacion;
  datos: InsumosNecesariosAdmin;
  editable: boolean;
  onCerrar: () => void;
  onGuardado: (previstos: PrevistoDeTipo[], requisitos: RequisitoDeTipo[], cambios: number) => void;
}) {
  const leida = useClasificacionInsumos();
  // Las categorías de esta lectura (activas o no): un Tipo puede conservar
  // una dada de baja. Para elegir, solo las de Repuestos.
  const clasificacion = { ...leida, categorias: datos.categorias };
  const [editor, setEditor] = useState<EditorInsumosNecesarios>(() =>
    editorInicial(datos, tipo.id),
  );
  const { pedido, errores, sinCambios } = validarInsumosNecesarios(editor, datos, tipo.id);
  const vigentes = requisitosDelTipo(datos, tipo.id).map((r) => r.categoria_id);
  const deRepuestos = {
    ...clasificacion,
    categorias: categoriasDeRepuestos(datos.categorias, vigentes),
  };
  const bloqueado = !editable;
  const cambiarRequisito = (indice: number, cambio: Partial<{ categoria_id: string; cantidad: string }>) =>
    setEditor({
      ...editor,
      requisitos: editor.requisitos.map((fila, i) => (i === indice ? { ...fila, ...cambio } : fila)),
    });

  return (
    <FormularioModal
      amplio
      titulo={`Repuestos necesarios · ${tipo.id} ${tipo.nombre}`}
      textoConfirmar={editable ? "Guardar" : "Cerrar"}
      listo={!editable || (pedido !== null && !sinCambios)}
      onCerrar={onCerrar}
      onConfirmar={async () => {
        if (!editable || pedido === null) return onCerrar();
        const resultado = await api.guardarInsumosNecesarios(actor.id, tipo.id, pedido);
        onGuardado(resultado.previstos, resultado.requisitos, resultado.cambios.length);
      }}
    >
      <p style={{ margin: "0 0 0.6rem", fontSize: "0.8rem", color: colores.suave }}>
        Cada requisito es una categoría de Repuestos y la cantidad que necesita cada trabajo
        (por ejemplo, Batería × 1). El repuesto concreto se elige al planificar o ejecutar la
        reparación, según la compatibilidad con el equipo y la disponibilidad. Los trabajos ya
        cargados no cambian.
        {!editable && " En este entorno (modo JSON) son de solo lectura."}
      </p>

      {editor.previstos.length > 0 && (
        <div
          style={{
            margin: "0 0 0.6rem",
            padding: "0.4rem 0.6rem",
            border: `1px solid ${colores.alerta}`,
            borderRadius: 4,
            fontSize: "0.8rem",
          }}
        >
          <p style={{ margin: "0 0 0.3rem" }}>
            Este Tipo conserva repuestos específicos configurados antes. Ya no se agregan ni se
            editan aquí; se mantienen sin cambios al guardar.
          </p>
          <ul style={{ margin: 0, paddingLeft: "1.1rem" }}>
            {editor.previstos.map((fila) => {
              const insumo = datos.insumos.find((i) => i.id === fila.insumo_id);
              return (
                <li key={fila.insumo_id}>
                  {insumo ? etiquetaInsumo(insumo, clasificacion) : fila.insumo_id} × {fila.cantidad}
                  {insumo?.unidad ? ` ${insumo.unidad}` : ""}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      <h4 style={{ margin: "0 0 0.3rem" }}>Requisitos por categoría de Repuestos</h4>
      {editor.requisitos.length === 0 ? (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.85rem", color: colores.suave }}>
          Ninguno.
        </p>
      ) : (
        <table style={{ borderCollapse: "collapse", fontSize: "0.85rem", width: "100%", marginBottom: "0.5rem" }}>
          <tbody>
            {editor.requisitos.map((fila, indice) => (
              <tr key={indice}>
                <td style={{ ...celda, color: colores.suave }}>{indice + 1}.</td>
                <td style={celda}>
                  <select
                    aria-label={`Categoría del requisito ${indice + 1}`}
                    value={fila.categoria_id}
                    disabled={bloqueado}
                    onChange={(e) => cambiarRequisito(indice, { categoria_id: e.target.value })}
                    style={estiloInput}
                  >
                    <option value="">Elegir la categoría…</option>
                    {opcionesCategoria(deRepuestos, {
                      soloVigentes: true,
                      conservar: vigentes.includes(fila.categoria_id) ? fila.categoria_id : null,
                    }).map((opcion) => (
                      <option key={opcion.id} value={opcion.id}>
                        {opcion.esSubcategoria ? "  " : ""}
                        {opcion.etiqueta}
                        {opcion.activo ? "" : " (de baja)"}
                      </option>
                    ))}
                  </select>
                </td>
                <td style={{ ...celda, width: "7rem" }}>
                  <input
                    aria-label={`Cantidad del requisito ${indice + 1}`}
                    inputMode="decimal"
                    value={fila.cantidad}
                    readOnly={bloqueado}
                    onChange={(e) => cambiarRequisito(indice, { cantidad: e.target.value })}
                    style={estiloInput}
                  />
                </td>
                <td style={{ ...celda, whiteSpace: "nowrap" }}>
                  {editable && (
                    <>
                      <Boton
                        variante="secundario"
                        disabled={indice === 0}
                        onClick={() =>
                          setEditor({ ...editor, requisitos: moverLinea(editor.requisitos, indice, -1) })
                        }
                      >
                        <span aria-label="Subir">↑</span>
                      </Boton>{" "}
                      <Boton
                        variante="secundario"
                        disabled={indice === editor.requisitos.length - 1}
                        onClick={() =>
                          setEditor({ ...editor, requisitos: moverLinea(editor.requisitos, indice, 1) })
                        }
                      >
                        <span aria-label="Bajar">↓</span>
                      </Boton>{" "}
                      <Boton
                        variante="secundario"
                        onClick={() =>
                          setEditor({
                            ...editor,
                            requisitos: editor.requisitos.filter((_, i) => i !== indice),
                          })
                        }
                      >
                        Quitar
                      </Boton>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {editable && (
        <div style={{ margin: "0 0 0.6rem" }}>
          <Boton
            variante="secundario"
            onClick={() =>
              setEditor({
                ...editor,
                requisitos: [...editor.requisitos, { categoria_id: "", cantidad: "1" }],
              })
            }
          >
            + Agregar requisito
          </Boton>
        </div>
      )}

      {editable && errores.length > 0 && (
        <ul style={{ margin: "0 0 0.6rem", paddingLeft: "1.1rem", color: colores.error, fontSize: "0.8rem" }}>
          {errores.map((error) => (
            <li key={error}>{error}</li>
          ))}
        </ul>
      )}
      {editable && sinCambios && (
        <p style={{ margin: "0 0 0.6rem", fontSize: "0.8rem", color: colores.suave }}>
          Sin cambios para guardar.
        </p>
      )}
    </FormularioModal>
  );
}
