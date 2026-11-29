/**
 * Usuarios y roles (DC27A, DEC-MI-12): Administración asigna uno o varios
 * roles a cada usuario; sus permisos se suman. Cada cambio queda auditado y
 * ningún cambio deja el sistema sin un Administrador activo (lo valida la
 * API). En el modo JSON se consulta pero no se cambia.
 *
 * VAL-37 (DEC-AJ-48): también el alta (con su rol y su usuario de acceso),
 * el nombre, activar o desactivar, «Restablecer contraseña» y, para un
 * usuario sin cuenta, «Habilitar acceso». La contraseña temporal es la de
 * UAT solo si el entorno la habilita; si no, una aleatoria que se muestra
 * una sola vez. Nunca se ve ni se pide la contraseña anterior.
 *
 * VAL-11: desde acá también se configuran los permisos de cada rol
 * (pestaña «Permisos por rol»).
 */

import { useCallback, useEffect, useState } from "react";

import { hayAccesoReal } from "../../api/client";
import * as api from "../../api/configuracion";
import {
  EncabezadoListado,
  FormularioModal,
  Mensajes,
  useComando,
} from "../../components/FormularioModal";
import { type ItemMenu, MenuAcciones } from "../../components/layout";
import { Modal } from "../../components/Modal";
import { Boton, Campo, colores, Etiqueta, estiloInput } from "../../components/ui";
import { rolesDe } from "../../lib/roles";
import type { ResultadoAcceso, RolUsuario, Usuario } from "../../types/api";
import { ROL } from "../ordenes-reparacion/etiquetas";
import { Permisos } from "./Permisos";
import { ROLES, alternarRol, mismosRoles, motivoParaNoGuardarRoles } from "./roles";
import {
  estadoAcceso,
  motivoParaNoDesactivar,
  problemaDelAlta,
  textoTemporal,
} from "./usuarios";

type Ventana =
  | { tipo: "alta" }
  | { tipo: "nombre"; usuario: Usuario }
  | { tipo: "estado"; usuario: Usuario }
  | { tipo: "restablecer"; usuario: Usuario }
  | { tipo: "acceso"; usuario: Usuario }
  | { tipo: "temporal"; resultado: ResultadoAcceso; titulo: string };

const TONO = { ok: colores.ok, aviso: "#b45309", suave: colores.suave } as const;
const NOTA = { fontSize: "0.8rem", color: colores.suave, margin: "0 0 0.6rem" } as const;

export function UsuariosRoles({
  actor,
  editable,
  onCambio,
}: {
  actor: Usuario;
  editable: boolean;
  onCambio: () => void;
}) {
  const [usuarios, setUsuarios] = useState<Usuario[]>([]);
  const [elegidos, setElegidos] = useState<Record<string, RolUsuario[]>>({});
  const [ventana, setVentana] = useState<Ventana | null>(null);
  const { error, setError, aviso, setAviso, ocupado, ejecutar } = useComando();
  const accesoReal = hayAccesoReal();

  const cargar = useCallback(() => {
    api
      .listarUsuarios()
      .then((lista) => {
        setUsuarios(lista);
        setElegidos(Object.fromEntries(lista.map((u) => [u.id, rolesDe(u)])));
      })
      .catch((causa: unknown) =>
        setError(causa instanceof Error ? causa.message : String(causa)),
      );
  }, [setError]);
  useEffect(cargar, [cargar]);

  const terminar = () => {
    cargar();
    onCambio();
  };

  /** El modal del comando se cierra solo; después, la temporal emitida. */
  const mostrarTemporal = (resultado: ResultadoAcceso, titulo: string) => {
    setTimeout(() => setVentana({ tipo: "temporal", resultado, titulo }), 0);
  };

  const guardar = (usuario: Usuario) => {
    void ejecutar(
      () => api.guardarRoles(actor.id, usuario.id, elegidos[usuario.id] ?? []),
      `Se guardaron los roles de ${usuario.nombre}.`,
    ).then((hecho) => hecho && terminar());
  };

  const acciones = (usuario: Usuario): ItemMenu[] => {
    if (!editable) return [];
    const items: ItemMenu[] = [
      {
        clave: "nombre",
        etiqueta: "Editar nombre",
        onElegir: () => setVentana({ tipo: "nombre", usuario }),
      },
      {
        clave: "estado",
        etiqueta: usuario.activo ? "Desactivar" : "Activar",
        onElegir: () => setVentana({ tipo: "estado", usuario }),
      },
    ];
    if (accesoReal) {
      items.push(
        usuario.con_acceso
          ? {
              clave: "restablecer",
              etiqueta: "Restablecer contraseña",
              grupo: "Acceso",
              onElegir: () => setVentana({ tipo: "restablecer", usuario }),
            }
          : {
              clave: "acceso",
              etiqueta: "Habilitar acceso",
              grupo: "Acceso",
              onElegir: () => setVentana({ tipo: "acceso", usuario }),
            },
      );
    }
    return items;
  };

  return (
    <section>
      <EncabezadoListado
        titulo="Usuarios y roles"
        nuevo={editable ? "Nuevo usuario" : undefined}
        onNuevo={() => setVentana({ tipo: "alta" })}
      />
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
        Un usuario puede tener varios roles: tiene los permisos de todos. El
        rol que habilitó cada acción queda en el historial de la Orden.
      </p>
      <Mensajes error={error} aviso={aviso} />
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", fontSize: "0.85rem" }}>
          <thead>
            <tr>
              <th style={{ textAlign: "left", padding: "0.25rem 0.5rem" }}>Usuario</th>
              <th style={{ textAlign: "left", padding: "0.25rem 0.5rem" }}>Estado</th>
              {ROLES.map((rol) => (
                <th key={rol} style={{ padding: "0.25rem 0.5rem" }}>
                  {ROL[rol]}
                </th>
              ))}
              <th />
            </tr>
          </thead>
          <tbody>
            {usuarios.map((usuario) => {
              const actuales = rolesDe(usuario);
              const propios = elegidos[usuario.id] ?? actuales;
              const cambiado = !mismosRoles(propios, actuales);
              const impedimento = cambiado
                ? motivoParaNoGuardarRoles(usuarios, usuario.id, propios)
                : null;
              return (
                <tr key={usuario.id}>
                  <td style={{ padding: "0.25rem 0.5rem" }}>
                    {usuario.nombre} ({usuario.id})
                    {usuario.usuario_acceso && (
                      <div style={{ color: colores.suave, fontSize: "0.75rem" }}>
                        usuario «{usuario.usuario_acceso}»
                      </div>
                    )}
                  </td>
                  <td style={{ padding: "0.25rem 0.5rem" }}>
                    <div style={{ display: "flex", gap: "0.25rem", flexWrap: "wrap" }}>
                      {estadoAcceso(usuario, accesoReal).map((estado) => (
                        <Etiqueta key={estado.texto} color={TONO[estado.tono]}>
                          {estado.texto}
                        </Etiqueta>
                      ))}
                    </div>
                  </td>
                  {ROLES.map((rol) => (
                    <td key={rol} style={{ padding: "0.25rem 0.5rem", textAlign: "center" }}>
                      <input
                        type="checkbox"
                        aria-label={`${usuario.nombre}: ${ROL[rol]}`}
                        disabled={!editable || ocupado}
                        checked={propios.includes(rol)}
                        onChange={(e) =>
                          setElegidos({
                            ...elegidos,
                            [usuario.id]: alternarRol(propios, rol, e.target.checked),
                          })
                        }
                      />
                    </td>
                  ))}
                  <td style={{ padding: "0.25rem 0.5rem", whiteSpace: "nowrap" }}>
                    <div style={{ display: "flex", gap: "0.3rem", alignItems: "center" }}>
                      <Boton
                        disabled={!editable || ocupado || !cambiado || impedimento !== null}
                        onClick={() => guardar(usuario)}
                      >
                        Guardar
                      </Boton>
                      <MenuAcciones
                        items={acciones(usuario)}
                        etiqueta={`Acciones de ${usuario.nombre}`}
                        soloIcono
                      />
                      {impedimento && (
                        <span role="note" style={{ color: colores.suave }}>
                          {impedimento}
                        </span>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {ventana?.tipo === "alta" && (
        <AltaUsuario
          actor={actor}
          accesoReal={accesoReal}
          onCerrar={() => setVentana(null)}
          onCreado={(resultado) => {
            setAviso(`Se creó ${resultado.usuario.nombre} (${resultado.usuario.id}).`);
            terminar();
            mostrarTemporal(resultado, "Usuario creado");
          }}
        />
      )}
      {ventana?.tipo === "nombre" && (
        <EditarNombre
          usuario={ventana.usuario}
          onCerrar={() => setVentana(null)}
          onGuardar={async (nombre) => {
            await api.editarUsuario(actor.id, ventana.usuario.id, { nombre });
            setAviso(`Se guardó el nombre de ${nombre}.`);
            terminar();
          }}
        />
      )}
      {ventana?.tipo === "estado" && (
        <ConfirmarEstado
          usuario={ventana.usuario}
          impedimento={motivoParaNoDesactivar(usuarios, actor.id, ventana.usuario)}
          onCerrar={() => setVentana(null)}
          onConfirmar={async () => {
            const activo = !ventana.usuario.activo;
            await api.editarUsuario(actor.id, ventana.usuario.id, { activo });
            setAviso(`${ventana.usuario.nombre} quedó ${activo ? "activo" : "inactivo"}.`);
            terminar();
          }}
        />
      )}
      {ventana?.tipo === "restablecer" && (
        <FormularioModal
          titulo="Restablecer contraseña"
          textoConfirmar="Restablecer"
          listo
          onCerrar={() => setVentana(null)}
          onConfirmar={async () => {
            const resultado = await api.restablecerContrasena(actor.id, ventana.usuario.id);
            setAviso(`Se restableció la contraseña de ${resultado.usuario.nombre}.`);
            terminar();
            mostrarTemporal(resultado, "Contraseña restablecida");
          }}
        >
          <p style={{ margin: "0 0 0.8rem" }}>
            {ventana.usuario.nombre} ({ventana.usuario.id}) va a recibir una contraseña
            temporal y tendrá que cambiarla al ingresar. Sus sesiones abiertas se cierran y la
            contraseña anterior deja de servir.
          </p>
        </FormularioModal>
      )}
      {ventana?.tipo === "acceso" && (
        <HabilitarAcceso
          usuario={ventana.usuario}
          onCerrar={() => setVentana(null)}
          onHabilitar={async (usuarioAcceso) => {
            const resultado = await api.habilitarAcceso(
              actor.id,
              ventana.usuario.id,
              usuarioAcceso,
            );
            setAviso(`Se habilitó el acceso de ${resultado.usuario.nombre}.`);
            terminar();
            mostrarTemporal(resultado, "Acceso habilitado");
          }}
        />
      )}
      {ventana?.tipo === "temporal" && (
        <VentanaTemporal
          titulo={ventana.titulo}
          resultado={ventana.resultado}
          onCerrar={() => setVentana(null)}
        />
      )}
    </section>
  );
}

function AltaUsuario({
  actor,
  accesoReal,
  onCerrar,
  onCreado,
}: {
  actor: Usuario;
  accesoReal: boolean;
  onCerrar: () => void;
  onCreado: (resultado: ResultadoAcceso) => void;
}) {
  const [nombre, setNombre] = useState("");
  const [usuarioAcceso, setUsuarioAcceso] = useState("");
  const [rol, setRol] = useState<RolUsuario | "">("");
  const problema = problemaDelAlta(nombre, usuarioAcceso, rol, accesoReal);
  return (
    <FormularioModal
      titulo="Nuevo usuario"
      textoConfirmar="Crear usuario"
      listo={problema === null}
      onCerrar={onCerrar}
      onConfirmar={async () => {
        const resultado = await api.crearUsuario(actor.id, {
          nombre: nombre.trim(),
          usuario_acceso: usuarioAcceso.trim().toLowerCase() || null,
          roles: rol ? [rol] : [],
        });
        onCreado(resultado);
      }}
    >
      <Campo etiqueta="Nombre y apellido">
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} style={estiloInput} />
      </Campo>
      <Campo etiqueta={accesoReal ? "Usuario de acceso" : "Usuario de acceso (opcional)"}>
        <input
          value={usuarioAcceso}
          autoComplete="off"
          placeholder="jperez"
          onChange={(e) => setUsuarioAcceso(e.target.value)}
          style={estiloInput}
        />
      </Campo>
      <Campo etiqueta="Rol">
        <select
          value={rol}
          onChange={(e) => setRol(e.target.value as RolUsuario | "")}
          style={estiloInput}
        >
          <option value="">Elegí un rol</option>
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {ROL[r]}
            </option>
          ))}
        </select>
      </Campo>
      {accesoReal && (
        <p style={NOTA}>
          Se crea con una contraseña temporal: al ingresar, la persona tiene que elegir una
          personal antes de usar el sistema.
        </p>
      )}
      {problema && (nombre || usuarioAcceso || rol) && (
        <p role="note" style={NOTA}>
          {problema}
        </p>
      )}
    </FormularioModal>
  );
}

function VentanaTemporal({
  titulo,
  resultado,
  onCerrar,
}: {
  titulo: string;
  resultado: ResultadoAcceso;
  onCerrar: () => void;
}) {
  const { usuario } = resultado;
  const texto = textoTemporal(resultado.contrasena_temporal, usuario.usuario_acceso);
  return (
    <Modal titulo={titulo} onCerrar={onCerrar} cerrarConFondo={false}>
      <p style={{ margin: "0 0 0.5rem" }}>
        {usuario.nombre} ({usuario.id})
        {usuario.usuario_acceso && <> · usuario «{usuario.usuario_acceso}»</>}
      </p>
      <p role="status" style={{ margin: "0 0 0.8rem", fontWeight: 600 }}>
        {texto ?? "Sin cuenta de acceso: este entorno no tiene inicio de sesión real."}
      </p>
      <div style={{ display: "flex", justifyContent: "flex-end" }}>
        <Boton onClick={onCerrar}>Listo</Boton>
      </div>
    </Modal>
  );
}

function EditarNombre({
  usuario,
  onCerrar,
  onGuardar,
}: {
  usuario: Usuario;
  onCerrar: () => void;
  onGuardar: (nombre: string) => Promise<void>;
}) {
  const [nombre, setNombre] = useState(usuario.nombre);
  const limpio = nombre.trim();
  return (
    <FormularioModal
      titulo={`Editar ${usuario.id}`}
      textoConfirmar="Guardar"
      listo={limpio !== "" && limpio !== usuario.nombre}
      onCerrar={onCerrar}
      onConfirmar={() => onGuardar(limpio)}
    >
      <Campo etiqueta="Nombre y apellido">
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} style={estiloInput} />
      </Campo>
    </FormularioModal>
  );
}

function ConfirmarEstado({
  usuario,
  impedimento,
  onCerrar,
  onConfirmar,
}: {
  usuario: Usuario;
  impedimento: string | null;
  onCerrar: () => void;
  onConfirmar: () => Promise<void>;
}) {
  const desactivar = usuario.activo;
  return (
    <FormularioModal
      titulo={desactivar ? "Desactivar usuario" : "Activar usuario"}
      textoConfirmar={desactivar ? "Desactivar" : "Activar"}
      listo={impedimento === null}
      onCerrar={onCerrar}
      onConfirmar={onConfirmar}
    >
      <p style={{ margin: "0 0 0.8rem" }}>
        {desactivar
          ? `${usuario.nombre} (${usuario.id}) no va a poder ingresar ni operar. Su historial se conserva.`
          : `${usuario.nombre} (${usuario.id}) va a poder ingresar y operar con sus roles.`}
      </p>
      {impedimento && (
        <p role="note" style={NOTA}>
          {impedimento}
        </p>
      )}
    </FormularioModal>
  );
}

function HabilitarAcceso({
  usuario,
  onCerrar,
  onHabilitar,
}: {
  usuario: Usuario;
  onCerrar: () => void;
  onHabilitar: (usuarioAcceso: string) => Promise<void>;
}) {
  const [usuarioAcceso, setUsuarioAcceso] = useState(usuario.usuario_acceso ?? "");
  const problema = problemaDelAlta(usuario.nombre, usuarioAcceso, usuario.rol, true);
  return (
    <FormularioModal
      titulo="Habilitar acceso"
      textoConfirmar="Habilitar"
      listo={problema === null}
      onCerrar={onCerrar}
      onConfirmar={() => onHabilitar(usuarioAcceso.trim().toLowerCase())}
    >
      <p style={{ margin: "0 0 0.8rem" }}>
        {usuario.nombre} ({usuario.id}) no tiene cuenta de acceso. Se crea con una contraseña
        temporal que tendrá que cambiar al ingresar.
      </p>
      <Campo etiqueta="Usuario de acceso">
        <input
          value={usuarioAcceso}
          autoComplete="off"
          onChange={(e) => setUsuarioAcceso(e.target.value)}
          style={estiloInput}
        />
      </Campo>
      {problema && usuarioAcceso && (
        <p role="note" style={NOTA}>
          {problema}
        </p>
      )}
    </FormularioModal>
  );
}

export type PestanaSistema = "usuarios" | "permisos";

/**
 * VAL-11: «Usuarios y roles» con sus dos pestañas: quién tiene cada rol y
 * qué puede hacer cada rol (los permisos por operación de los catálogos,
 * en matriz, y los demás). La pestaña es la subsección de la ruta
 * (`#/configuracion/usuarios` o `#/configuracion/permisos`).
 */
export function UsuariosYPermisos({
  actor,
  editable,
  onCambio,
  pestana,
  onPestana,
}: {
  actor: Usuario;
  editable: boolean;
  onCambio: () => void;
  pestana: PestanaSistema;
  onPestana: (pestana: PestanaSistema) => void;
}) {
  const pestanas: { id: PestanaSistema; titulo: string }[] = [
    { id: "usuarios", titulo: "Usuarios" },
    { id: "permisos", titulo: "Permisos por rol" },
  ];
  return (
    <div>
      <div
        role="tablist"
        aria-label="Usuarios y roles"
        style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", marginBottom: "0.8rem" }}
      >
        {pestanas.map((p) => (
          <button
            key={p.id}
            type="button"
            role="tab"
            id={`pestana-${p.id}`}
            aria-selected={pestana === p.id}
            aria-controls="panel-usuarios-roles"
            onClick={() => onPestana(p.id)}
            className={`rt-btn${pestana === p.id ? " rt-btn--primario" : ""}`}
          >
            {p.titulo}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="panel-usuarios-roles" aria-labelledby={`pestana-${pestana}`}>
        {pestana === "usuarios" ? (
          <UsuariosRoles actor={actor} editable={editable} onCambio={onCambio} />
        ) : (
          <Permisos actor={actor} editable={editable} onCambio={onCambio} />
        )}
      </div>
    </div>
  );
}
