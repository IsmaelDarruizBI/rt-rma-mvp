/**
 * Selector de modelos de equipo (DEC-AJ-14; catálogo de productos v2,
 * DEC-AJ-52): compatibilidades aprobadas o pendientes de un Repuesto.
 */

import { useState } from "react";

import { Boton, colores, estiloInput } from "../../components/ui";
import {
  type ClasificacionInsumos,
  agregarModelos,
  alternarModelo,
  buscarModelos,
  nombreModeloClasificacion,
} from "../inventario/clasificacion";

/**
 * Modelos compatibles: «Universal» o una lista elegida con búsqueda. Pensado
 * para muchos modelos: se filtra por nombre o código y se pueden agregar
 * todos los visibles de una vez («iPhone 14» agrega sus variantes). Un
 * modelo dado de baja no se agrega, pero se conserva si ya estaba.
 */
export function SelectorModelos({
  seleccionados,
  previos,
  clasificacion,
  onCambiar,
  textoUniversal = "Universal: sirve para todos los modelos",
  textoRestringido = "Solo para algunos modelos",
  avisoVacio = "Elegí al menos un modelo; sin modelos el repuesto queda universal.",
}: {
  seleccionados: string[];
  previos: string[];
  clasificacion: ClasificacionInsumos;
  onCambiar: (modelos: string[]) => void;
  textoUniversal?: string;
  textoRestringido?: string;
  avisoVacio?: string;
}) {
  const [restringido, setRestringido] = useState(seleccionados.length > 0);
  const [buscar, setBuscar] = useState("");
  const visibles = buscarModelos(clasificacion.modelos, buscar);
  return (
    <div>
      <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap", fontSize: "0.85rem", marginBottom: "0.4rem" }}>
        <label style={{ display: "flex", gap: "0.3rem", alignItems: "center" }}>
          <input
            type="radio"
            checked={!restringido}
            onChange={() => {
              setRestringido(false);
              onCambiar([]);
            }}
          />
          {textoUniversal}
        </label>
        <label style={{ display: "flex", gap: "0.3rem", alignItems: "center" }}>
          <input type="radio" checked={restringido} onChange={() => setRestringido(true)} />
          {textoRestringido}
        </label>
      </div>
      {restringido && (
        <>
          {seleccionados.length > 0 ? (
            <div style={{ display: "flex", gap: "0.3rem", flexWrap: "wrap", marginBottom: "0.4rem" }}>
              {seleccionados.map((id) => (
                <button
                  key={id}
                  type="button"
                  className="rt-btn"
                  title="Quitar"
                  onClick={() => onCambiar(alternarModelo(seleccionados, id))}
                  style={{ fontSize: "0.75rem", padding: "0.1rem 0.4rem" }}
                >
                  {nombreModeloClasificacion(id, clasificacion)} ✕
                </button>
              ))}
            </div>
          ) : (
            <p style={{ margin: "0 0 0.4rem", fontSize: "0.8rem", color: colores.alerta }}>
              {avisoVacio}
            </p>
          )}
          <div style={{ display: "flex", gap: "0.4rem", alignItems: "flex-end", flexWrap: "wrap" }}>
            <label style={{ flex: "1 1 200px" }}>
              <span style={{ display: "block", fontSize: "0.75rem", color: colores.suave }}>Buscar modelo</span>
              <input value={buscar} placeholder="iPhone 14" onChange={(e) => setBuscar(e.target.value)} style={estiloInput} />
            </label>
            <Boton
              variante="secundario"
              disabled={!buscar.trim() || visibles.every((m) => !m.activo || seleccionados.includes(m.id))}
              onClick={() => onCambiar(agregarModelos(seleccionados, visibles))}
            >
              Agregar los {visibles.filter((m) => m.activo).length} visibles
            </Boton>
            <Boton variante="secundario" disabled={seleccionados.length === 0} onClick={() => onCambiar([])}>
              Quitar todos
            </Boton>
          </div>
          <div
            style={{
              maxHeight: 180,
              overflowY: "auto",
              border: `1px solid ${colores.borde}`,
              borderRadius: 6,
              padding: "0.3rem 0.5rem",
              marginTop: "0.4rem",
              fontSize: "0.85rem",
            }}
          >
            {visibles.map((m) => {
              const elegido = seleccionados.includes(m.id);
              const bloqueado = !m.activo && !elegido && !previos.includes(m.id);
              return (
                <label key={m.id} style={{ display: "flex", gap: "0.4rem", color: bloqueado ? colores.suave : undefined }}>
                  <input
                    type="checkbox"
                    checked={elegido}
                    disabled={bloqueado}
                    onChange={() => onCambiar(alternarModelo(seleccionados, m.id))}
                  />
                  {m.nombre}
                  <span style={{ color: colores.suave }}>
                    {m.id}
                    {m.activo ? "" : " · de baja"}
                  </span>
                </label>
              );
            })}
            {visibles.length === 0 && <span style={{ color: colores.suave }}>Ningún modelo coincide.</span>}
          </div>
        </>
      )}
    </div>
  );
}
