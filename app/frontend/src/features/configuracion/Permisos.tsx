/**
 * Permisos por rol (DC08, DC27B; DEC-MI-12). Cada acción se habilita para
 * los roles elegidos; los predeterminados son los que el sistema traía. Un
 * permiso es necesario pero no suficiente: siguen valiendo las reglas de
 * cada caso (el técnico titular de la toma, el estado de la Orden...). Los
 * permisos de administración no se configuran. Cada cambio queda auditado.
 *
 * Configuración v2 (CFG-03): una acción puede requerir una consulta (crear
 * OC requiere ver Compras). Al habilitar la acción para un rol, primero se
 * habilita su consulta; quitar una consulta que otra acción del rol
 * necesita se impide, con el motivo. Después de guardar, la app vuelve a
 * leer los permisos del usuario (rigen desde el pedido siguiente).
 *
 * VAL-11: los permisos de cada catálogo administrable se ven en una matriz
 * compacta (roles × Consultar, Crear, Editar, Desactivar, Eliminar); cada
 * celda se guarda al marcarla y habilita antes lo que la acción requiere.
 * Los demás permisos siguen en la lista agrupada.
 */

import { useCallback, useEffect, useState } from "react";

import * as api from "../../api/configuracion";
import type { PermisoConfigurable } from "../../api/configuracion";
import { Boton, colores } from "../../components/ui";
import type { RolUsuario, Usuario } from "../../types/api";
import { ROL } from "../ordenes-reparacion/etiquetas";
import { NOMBRE_OPERACION, OPERACIONES } from "./catalogos";
import {
  type CatalogoEnMatriz,
  type GuardadoPermiso,
  ROLES_MATRIZ,
  catalogoCambiado,
  planAlMarcar,
  planRestablecer,
  separarPermisos,
  textoDelPlan,
} from "./matrizPermisos";
import {
  ROLES,
  accionesQueLoRequieren,
  alternarRol,
  consultasAHabilitar,
  mismosRoles as igual,
  puedeGuardarPermiso,
} from "./roles";

export function Permisos({
  actor,
  editable,
  onCambio,
}: {
  actor: Usuario;
  editable: boolean;
  onCambio: () => void;
}) {
  const [permisos, setPermisos] = useState<PermisoConfigurable[]>([]);
  const [elegidos, setElegidos] = useState<Record<string, RolUsuario[]>>({});
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);

  const cargar = useCallback(() => {
    api
      .listarPermisos()
      .then((lista) => {
        setPermisos(lista);
        setElegidos(Object.fromEntries(lista.map((p) => [p.codigo, p.vigentes])));
      })
      .catch((causa: unknown) =>
        setError(causa instanceof Error ? causa.message : String(causa)),
      );
  }, []);
  useEffect(cargar, [cargar]);

  const guardar = (permiso: PermisoConfigurable, roles: RolUsuario[]) => {
    setOcupado(true);
    setError(null);
    setAviso(null);
    const previas = consultasAHabilitar(permiso, roles, permisos);
    (async () => {
      for (const consulta of previas) {
        await api.guardarPermiso(actor.id, consulta.codigo, consulta.roles);
      }
      await api.guardarPermiso(actor.id, permiso.codigo, roles);
    })()
      .then(() => {
        setAviso(
          `Se guardó «${permiso.descripcion}».` +
            (previas.length
              ? ` También se habilitó «${previas.map((c) => c.descripcion).join("», «")}», que lo requiere.`
              : ""),
        );
        cargar();
        onCambio();
      })
      .catch((causa: unknown) => {
        setError(causa instanceof Error ? causa.message : String(causa));
        // QA D, M1: una consulta requerida pudo guardarse antes del fallo.
        cargar();
        onCambio();
      })
      .finally(() => setOcupado(false));
  };

  /** VAL-11: los guardados de la matriz, en orden (lo requerido primero). */
  const guardarPlan = (plan: GuardadoPermiso[], texto: string) => {
    if (plan.length === 0) return;
    setOcupado(true);
    setError(null);
    setAviso(null);
    (async () => {
      for (const paso of plan) {
        await api.guardarPermiso(actor.id, paso.codigo, paso.roles);
      }
    })()
      .then(() => setAviso(texto))
      .catch((causa: unknown) => setError(causa instanceof Error ? causa.message : String(causa)))
      .finally(() => {
        // Un paso pudo guardarse antes de un fallo: se vuelve a leer igual.
        cargar();
        onCambio();
        setOcupado(false);
      });
  };

  const marcarCelda = (codigo: string, rol: RolUsuario, marcado: boolean) => {
    const plan = planAlMarcar(permisos, codigo, rol, marcado);
    if ("impedido" in plan) {
      setAviso(null);
      setError(plan.impedido);
      return;
    }
    guardarPlan(plan.guardar, textoDelPlan(plan.guardar, rol, marcado));
  };

  const { catalogos, otros } = separarPermisos(permisos);
  const grupos = [...new Set(otros.map((p) => p.grupo))];

  return (
    <section>
      <h3 style={{ margin: "0 0 0.5rem" }}>Permisos por rol</h3>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
        Un permiso habilita la acción, pero siguen valiendo las reglas de cada
        caso. Los de administración no se cambian.
      </p>
      {error && <p role="alert">{error}</p>}
      {aviso && <p role="status">{aviso}</p>}
      {catalogos.length > 0 && (
        <div style={{ marginBottom: "1rem" }}>
          <h4 style={{ margin: "0 0 0.3rem" }}>Catálogos</h4>
          <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
            Qué puede hacer cada rol en cada catálogo. Cada casilla se guarda al marcarla; habilitar
            una acción habilita también Consultar. Eliminar solo borra lo que no tiene relaciones ni
            historial (si no, se desactiva).
          </p>
          <div
            style={{
              display: "grid",
              gap: "0.8rem",
              gridTemplateColumns: "repeat(auto-fill, minmax(min(100%, 360px), 1fr))",
            }}
          >
            {catalogos.map((entrada) => (
              <MatrizCatalogo
                key={entrada.catalogo.prefijo}
                entrada={entrada}
                todos={permisos}
                bloqueado={!editable || ocupado}
                onMarcar={marcarCelda}
                onRestablecer={() =>
                  guardarPlan(
                    planRestablecer(Object.values(entrada.permisos)),
                    `Se restablecieron los permisos de «${entrada.catalogo.titulo}».`,
                  )
                }
              />
            ))}
          </div>
        </div>
      )}
      {grupos.map((grupo) => (
        <div key={grupo} style={{ marginBottom: "0.8rem" }}>
          <h4 style={{ margin: "0 0 0.3rem" }}>{grupo}</h4>
          <div style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse", fontSize: "0.85rem" }}>
            <thead>
              <tr>
                <th style={{ textAlign: "left", padding: "0.2rem 0.5rem" }}>Acción</th>
                {ROLES.map((rol) => (
                  <th key={rol} style={{ padding: "0.2rem 0.5rem" }}>
                    {ROL[rol]}
                  </th>
                ))}
                <th />
              </tr>
            </thead>
            <tbody>
              {otros
                .filter((p) => p.grupo === grupo)
                .map((permiso) => {
                  const propios = elegidos[permiso.codigo] ?? permiso.vigentes;
                  const bloqueado = !editable || ocupado || !permiso.configurable;
                  const distinto = !igual(permiso.vigentes, permiso.predeterminados);
                  const dependientes = accionesQueLoRequieren(permiso, propios, permisos);
                  const requeridas = (permiso.requiere ?? [])
                    .map((c) => permisos.find((p) => p.codigo === c)?.descripcion ?? c);
                  return (
                    <tr key={permiso.codigo}>
                      <td style={{ padding: "0.2rem 0.5rem" }}>
                        {permiso.descripcion}
                        {permiso.consulta && " (consulta)"}
                        {distinto && (
                          <span style={{ color: colores.suave }}> · cambiado</span>
                        )}
                        {requeridas.length > 0 && (
                          <div style={{ fontSize: "0.75rem", color: colores.suave }}>
                            Requiere: {requeridas.join(", ")}
                          </div>
                        )}
                        {dependientes.length > 0 && (
                          <div role="alert" style={{ fontSize: "0.75rem", color: colores.error }}>
                            Primero quitá ese rol de: {dependientes.join(", ")}
                          </div>
                        )}
                      </td>
                      {ROLES.map((rol) => (
                        <td key={rol} style={{ padding: "0.2rem 0.5rem", textAlign: "center" }}>
                          <input
                            type="checkbox"
                            aria-label={`${permiso.descripcion}: ${ROL[rol]}`}
                            disabled={bloqueado}
                            checked={propios.includes(rol)}
                            onChange={(e) =>
                              setElegidos({
                                ...elegidos,
                                [permiso.codigo]: alternarRol(propios, rol, e.target.checked),
                              })
                            }
                          />
                        </td>
                      ))}
                      <td style={{ padding: "0.2rem 0.5rem", whiteSpace: "nowrap" }}>
                        {permiso.configurable ? (
                          <>
                            <Boton
                              disabled={
                                bloqueado ||
                                !puedeGuardarPermiso(permiso, propios) ||
                                dependientes.length > 0
                              }
                              onClick={() => guardar(permiso, propios)}
                            >
                              Guardar
                            </Boton>{" "}
                            {distinto && (
                              <button
                                type="button"
                                disabled={
                                  bloqueado ||
                                  accionesQueLoRequieren(permiso, permiso.predeterminados, permisos)
                                    .length > 0
                                }
                                onClick={() => guardar(permiso, permiso.predeterminados)}
                              >
                                Restablecer
                              </button>
                            )}
                          </>
                        ) : (
                          <span style={{ color: colores.suave }}>fijo</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
          </div>
        </div>
      ))}
    </section>
  );
}

/**
 * VAL-11: la matriz de un catálogo. Filas: los cuatro roles; columnas:
 * Consultar, Crear, Editar, Desactivar y Eliminar.
 */
function MatrizCatalogo({
  entrada,
  todos,
  bloqueado,
  onMarcar,
  onRestablecer,
}: {
  entrada: CatalogoEnMatriz<PermisoConfigurable>;
  todos: PermisoConfigurable[];
  bloqueado: boolean;
  onMarcar: (codigo: string, rol: RolUsuario, marcado: boolean) => void;
  onRestablecer: () => void;
}) {
  const { catalogo, permisos } = entrada;
  const lista = Object.values(permisos);
  const cambiado = catalogoCambiado(lista);
  const consultar = permisos.CONSULTAR;
  // Lo que Consultar requiere fuera del catálogo (ver el inventario...).
  const requeridas = (consultar?.requiere ?? []).map(
    (codigo) => todos.find((p) => p.codigo === codigo)?.descripcion ?? codigo,
  );
  const celda = { padding: "0.2rem 0.35rem", textAlign: "center" } as const;
  return (
    <div
      style={{
        border: `1px solid ${colores.borde}`,
        borderRadius: 6,
        padding: "0.5rem 0.6rem",
        minWidth: 0,
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "0.4rem",
          flexWrap: "wrap",
        }}
      >
        <strong style={{ fontSize: "0.9rem" }}>
          {catalogo.titulo}
          {cambiado && <span style={{ color: colores.suave, fontWeight: 400 }}> · cambiado</span>}
        </strong>
        {cambiado && (
          <button type="button" disabled={bloqueado} onClick={onRestablecer}>
            Restablecer
          </button>
        )}
      </div>
      <div style={{ overflowX: "auto" }}>
        <table
          aria-label={`Permisos de ${catalogo.titulo} por rol`}
          style={{ borderCollapse: "collapse", fontSize: "0.8rem", width: "100%" }}
        >
          <thead>
            <tr>
              <th style={{ ...celda, textAlign: "left" }}>Rol</th>
              {OPERACIONES.map((operacion) => (
                <th key={operacion} scope="col" style={celda}>
                  {NOMBRE_OPERACION[operacion]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROLES_MATRIZ.map((rol) => (
              <tr key={rol}>
                <th scope="row" style={{ ...celda, textAlign: "left", fontWeight: 400 }}>
                  {ROL[rol]}
                </th>
                {OPERACIONES.map((operacion) => {
                  const permiso = permisos[operacion];
                  if (!permiso) {
                    return (
                      <td key={operacion} style={{ ...celda, color: colores.suave }}>
                        —
                      </td>
                    );
                  }
                  return (
                    <td key={operacion} style={celda}>
                      <input
                        type="checkbox"
                        aria-label={`${catalogo.titulo}: ${NOMBRE_OPERACION[operacion]} — ${ROL[rol]}`}
                        title={permiso.descripcion}
                        disabled={bloqueado || !permiso.configurable}
                        checked={permiso.vigentes.includes(rol)}
                        onChange={(e) => onMarcar(permiso.codigo, rol, e.target.checked)}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {requeridas.length > 0 && (
        <p style={{ margin: "0.3rem 0 0", fontSize: "0.75rem", color: colores.suave }}>
          Consultar requiere: {requeridas.join(", ")}.
        </p>
      )}
    </div>
  );
}
