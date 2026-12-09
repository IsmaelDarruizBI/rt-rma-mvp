/**
 * REQ005: los datos del cliente, editables desde cualquier Orden. Muestra
 * los datos de hoy si difieren de los que conserva la Orden (por ejemplo,
 * una cerrada: ella y sus documentos no cambian).
 */

import { useEffect, useState } from "react";

import * as api from "../../api/ordenes";
import { Boton, Campo, colores, estiloInput } from "../../components/ui";
import type { Cliente, Orden, Usuario } from "../../types/api";
import { difiereDeLaOrden, errorDeCliente, puedeEditarCliente } from "./datosCliente";

export function EditarCliente({
  orden,
  actor,
  ocupado,
  ejecutarComando,
}: {
  orden: Orden;
  actor: Usuario | null;
  ocupado: boolean;
  ejecutarComando: (comando: () => Promise<Orden>) => Promise<boolean>;
}) {
  const puede = puedeEditarCliente(actor);
  const copia = orden.cliente;
  const [vigente, setVigente] = useState<Cliente | null>(null);
  const [editando, setEditando] = useState(false);
  const [nombre, setNombre] = useState("");
  const [telefono, setTelefono] = useState("");
  const [email, setEmail] = useState("");
  const [fallo, setFallo] = useState(false);

  const ordenId = orden.id;
  // También al cambiar la Orden: una edición agrega historial.
  const version = orden.historial.length;
  useEffect(() => {
    if (!puede) return;
    let vivo = true;
    api
      .clienteVigente(ordenId)
      .then((cliente) => {
        if (!vivo) return;
        setVigente(cliente);
        setFallo(false);
      })
      // Sin el dato no se edita: podría pisar uno más nuevo.
      .catch(() => vivo && setFallo(true));
    return () => {
      vivo = false;
    };
  }, [puede, ordenId, version]);

  if (!puede || !copia || !actor) return null;

  if (!editando) {
    return (
      <div style={{ margin: "0.3rem 0", fontSize: "0.85rem" }}>
        {vigente && difiereDeLaOrden(vigente, copia) && (
          <p style={{ margin: "0 0 0.3rem", color: colores.suave }}>
            Datos actuales del cliente: {vigente.nombre_apellido} · {vigente.telefono}
            {vigente.email ? ` · ${vigente.email}` : ""}
          </p>
        )}
        <Boton
          variante="secundario"
          disabled={ocupado || !vigente}
          onClick={() => {
            if (!vigente) return;
            setNombre(vigente.nombre_apellido);
            setTelefono(vigente.telefono);
            setEmail(vigente.email ?? "");
            setEditando(true);
          }}
        >
          Editar datos del cliente
        </Boton>
        {fallo && (
          <span style={{ marginLeft: "0.5rem", color: colores.alerta }}>
            No se pudieron leer los datos actuales del cliente.
          </span>
        )}
      </div>
    );
  }

  const datos = { nombre_apellido: nombre, telefono, email: email.trim() || null };
  const error = errorDeCliente(datos);
  return (
    <div
      style={{
        margin: "0.5rem 0",
        padding: "0.6rem 0.8rem",
        border: `1px solid ${colores.borde}`,
        borderRadius: 6,
        maxWidth: 420,
      }}
    >
      <Campo etiqueta="Nombre y apellido">
        <input value={nombre} maxLength={200} onChange={(e) => setNombre(e.target.value)} style={estiloInput} />
      </Campo>
      <Campo etiqueta="Teléfono">
        <input value={telefono} maxLength={40} onChange={(e) => setTelefono(e.target.value)} style={estiloInput} />
      </Campo>
      <Campo etiqueta="Email (opcional)">
        <input value={email} maxLength={200} onChange={(e) => setEmail(e.target.value)} style={estiloInput} />
      </Campo>
      <p style={{ margin: "0 0 0.4rem", fontSize: "0.8rem", color: colores.suave }}>
        Los documentos ya emitidos no cambian.
      </p>
      {error && (
        <p role="alert" style={{ margin: "0 0 0.4rem", fontSize: "0.8rem", color: colores.alerta }}>
          {error}
        </p>
      )}
      <div style={{ display: "flex", gap: "0.4rem" }}>
        <Boton
          disabled={ocupado || error !== null}
          onClick={() =>
            void ejecutarComando(() => api.editarCliente(ordenId, actor.id, datos)).then((ok) => {
              if (ok) setEditando(false);
            })
          }
        >
          Guardar
        </Boton>
        <Boton variante="secundario" disabled={ocupado} onClick={() => setEditando(false)}>
          Cancelar
        </Boton>
      </div>
    </div>
  );
}
