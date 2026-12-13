/**
 * REQ013 con REQ014: la ventana «Buscar cliente o equipo» de Nueva Orden.
 *
 * Consulta `GET /api/clients/search` mientras se escribe (con una espera
 * corta) o con Enter, y muestra los clientes con sus equipos. Cada
 * resultado se carga como «solo el cliente» o «cliente y equipo»; cargar
 * cierra la ventana. Los avisos (Orden abierta, IMEI en varios clientes)
 * son informativos (D-2). La lógica pura está en `buscadorClientes.ts`.
 */

import { useEffect, useRef, useState } from "react";

import { buscarClientes } from "../../api/clientes";
import { ApiError } from "../../api/client";
import { Modal } from "../../components/Modal";
import { Boton, Campo, colores, estiloInput, fechaCorta } from "../../components/ui";
import type { BusquedaClientes, ClienteBuscado, EquipoDeCliente } from "../../types/api";
import {
  AYUDA_BUSCADOR,
  ESPERA_BUSQUEDA_MS,
  avisoImeiVariosClientes,
  avisoOrdenAbierta,
  avisoTruncado,
  debeConsultar,
  etiquetaEquipo,
  textoOrdenes,
} from "./buscadorClientes";

export function VentanaBuscadorClientes({
  usuarioId,
  consultaInicial,
  onCerrar,
  onCargarCliente,
  onCargarClienteYEquipo,
}: {
  usuarioId: string;
  /** El DNI ya escrito en el formulario, si lo hay. */
  consultaInicial: string;
  onCerrar: () => void;
  onCargarCliente: (cliente: ClienteBuscado) => void;
  onCargarClienteYEquipo: (cliente: ClienteBuscado, equipo: EquipoDeCliente) => void;
}) {
  const [consulta, setConsulta] = useState(consultaInicial);
  const [resultado, setResultado] = useState<BusquedaClientes | null>(null);
  const [buscando, setBuscando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Solo vale la respuesta de la última consulta.
  const ultima = useRef(0);
  const temporizador = useRef<number | null>(null);

  function consultar(texto: string) {
    const numero = ++ultima.current;
    if (!debeConsultar(texto)) {
      setResultado(null);
      setError(null);
      setBuscando(false);
      return;
    }
    setBuscando(true);
    setError(null);
    buscarClientes(texto.trim(), usuarioId)
      .then((respuesta) => {
        if (numero === ultima.current) setResultado(respuesta);
      })
      .catch((fallo: unknown) => {
        if (numero !== ultima.current) return;
        setResultado(null);
        setError(
          fallo instanceof ApiError
            ? fallo.message
            : "No se pudo buscar. Cargá los datos a mano.",
        );
      })
      .finally(() => {
        if (numero === ultima.current) setBuscando(false);
      });
  }

  // Espera corta entre lo que se escribe y la consulta.
  useEffect(() => {
    const espera = window.setTimeout(() => consultar(consulta), ESPERA_BUSQUEDA_MS);
    temporizador.current = espera;
    return () => window.clearTimeout(espera);
  }, [consulta]);

  const avisoImei = resultado ? avisoImeiVariosClientes(resultado) : null;
  const truncado = resultado ? avisoTruncado(resultado) : null;

  return (
    <Modal titulo="Buscar cliente o equipo" onCerrar={onCerrar} amplio sobreModal>
      <Campo etiqueta="DNI, nombre, apellido o IMEI">
        <input
          type="search"
          value={consulta}
          autoComplete="off"
          onChange={(evento) => setConsulta(evento.target.value)}
          onKeyDown={(evento) => {
            if (evento.key === "Enter") {
              evento.preventDefault();
              // Enter consulta ya: la espera pendiente no repite la consulta.
              if (temporizador.current !== null) window.clearTimeout(temporizador.current);
              temporizador.current = null;
              consultar(consulta);
            }
          }}
          style={estiloInput}
        />
      </Campo>
      <p
        role="status"
        style={{ margin: "-0.3rem 0 0.6rem", fontSize: "0.8rem", color: colores.suave }}
      >
        {buscando ? "Buscando…" : AYUDA_BUSCADOR}
      </p>
      {error && (
        <p role="alert" style={{ margin: "0 0 0.6rem", fontSize: "0.85rem", color: colores.alerta }}>
          {error}
        </p>
      )}
      {resultado && (
        <div role="region" aria-label="Clientes encontrados" style={{ fontSize: "0.85rem" }}>
          <p role="status" style={{ margin: "0 0 0.5rem" }}>
            {resultado.mensaje}
          </p>
          {avisoImei && (
            <p role="status" style={{ margin: "0 0 0.5rem", color: colores.alerta, fontWeight: 600 }}>
              {avisoImei}
            </p>
          )}
          {resultado.clientes.map((cliente) => (
            <ResultadoCliente
              key={cliente.cliente_id}
              cliente={cliente}
              onCargarCliente={() => onCargarCliente(cliente)}
              onCargarEquipo={(equipo) => onCargarClienteYEquipo(cliente, equipo)}
            />
          ))}
          {truncado && (
            <p role="status" style={{ margin: "0 0 0.5rem", color: colores.suave }}>
              {truncado}
            </p>
          )}
        </div>
      )}
      <div style={{ marginTop: "0.6rem" }}>
        <Boton variante="secundario" onClick={onCerrar}>
          Cerrar sin cargar
        </Boton>
      </div>
    </Modal>
  );
}

function ResultadoCliente({
  cliente,
  onCargarCliente,
  onCargarEquipo,
}: {
  cliente: ClienteBuscado;
  onCargarCliente: () => void;
  onCargarEquipo: (equipo: EquipoDeCliente) => void;
}) {
  return (
    <div
      style={{
        border: `1px solid ${colores.borde}`,
        borderRadius: 6,
        padding: "0.5rem 0.7rem",
        margin: "0 0 0.6rem",
        background: colores.fondo,
      }}
    >
      <div>
        <strong>{cliente.nombre}</strong>
        {cliente.dni ? ` · DNI ${cliente.dni}` : " · sin DNI"} · {cliente.telefono}
        {cliente.email ? ` · ${cliente.email}` : ""}
        <span style={{ color: colores.suave }}>
          {" "}
          · {textoOrdenes(cliente.ordenes)}
          {cliente.ultima_orden_en ? `, la última ${fechaCorta(cliente.ultima_orden_en)}` : ""}
        </span>
      </div>
      <div style={{ margin: "0.35rem 0" }}>
        <Boton
          variante="secundario"
          onClick={onCargarCliente}
          etiquetaAccesible={`Cargar solo el cliente ${cliente.nombre}`}
        >
          Cargar solo el cliente
        </Boton>
      </div>
      {cliente.equipos.length > 0 && (
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {cliente.equipos.map((equipo) => {
            const ordenAbierta = avisoOrdenAbierta(equipo);
            return (
              <li
                key={equipo.equipo_id}
                style={{
                  borderTop: `1px solid ${colores.borde}`,
                  padding: "0.35rem 0",
                  display: "flex",
                  gap: "0.5rem",
                  alignItems: "center",
                  flexWrap: "wrap",
                }}
              >
                <span style={{ flex: "1 1 14rem" }}>
                  {etiquetaEquipo(equipo)}
                  <span style={{ color: colores.suave }}>
                    {" "}
                    · última {equipo.ultima_orden_id} ({fechaCorta(equipo.ultima_orden_en)})
                  </span>
                  {ordenAbierta && (
                    <span style={{ display: "block", color: colores.alerta, fontWeight: 600 }}>
                      {ordenAbierta}
                    </span>
                  )}
                </span>
                <Boton
                  variante="secundario"
                  onClick={() => onCargarEquipo(equipo)}
                  etiquetaAccesible={`Cargar ${cliente.nombre} y ${etiquetaEquipo(equipo)}`}
                >
                  Cargar cliente y equipo
                </Boton>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
