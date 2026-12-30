# Pendientes de producto

Decisiones de producto tomadas durante el UAT que todavía no están implementadas. Cada entrada dice qué está decidido, cómo está hoy y qué falta. No reemplaza al registro de decisiones funcionales de `rt-rma-app` (`business/decisions/`): si un pendiente cambia la definición funcional, se resuelve allí.

Registrado el 28/10/2026, con `mvp-v2` en `a8dd74b`.

| N.º | Pendiente | Área | Estado |
|---|---|---|---|
| P-01 | Buscador técnico en el alta RT_INTERNO, con GB y color obligatorios | Ingreso de equipos | Decidido, sin implementar |
| P-02 | Números de modelo del fabricante en el catálogo técnico | Catálogo técnico | Esperando información verificada |
| P-03 | Modelos de la línea iPhone 18 | Catálogo técnico | Excluidos hasta validar; desde DEC-AJ-12 y 13 se pueden cargar desde Configuración (local) |
| P-04 | Garantía de 180 días en los Términos y Condiciones | Comprobante de entrega | Resuelto por DEC-AJ-09; implementado en local |
| P-05 | Cláusulas sobre el retiro por terceros | Comprobante de entrega | Resuelto por DEC-AJ-09; implementado en local |
| P-06 | Override por falta de stock: cualquier usuario y sin stock negativo | Inventario | Implementado en el MVP; falta actualizar BR-REP-003 |
| P-07 | Jerarquía y compatibilidad de insumos | Inventario | Resuelto por DEC-AJ-14; implementado en local |
| P-08 | Apartados 6 y 18 de los Términos y Condiciones | Comprobante de entrega | Revisión pendiente |
| P-09 | Motivo del ajuste comercial fuera de los comprobantes | Comprobantes | Implementado en local; confirmar |
| P-10 | Revertir el retiro de un ajuste comercial | Ajuste comercial | Decisión pendiente |
| P-11 | Tope del ajuste de importe fijo solo al revertir o corregir | Ajuste comercial | Decisión pendiente |
| P-12 | Pieza preferida por requisito | Insumos y Compras | Sin decidir |
| P-13 | Importación masiva de la clasificación de insumos | Insumos | Sin decidir |
| P-14 | Reportes de consumo por categoría y por origen del precio | Reportes | Sin decidir |
| P-15 | Stock mínimo por categoría y modelo | Inventario | Sin decidir |
| P-16 | Precios multimarca en la importación | Precios | Fuera por D-13.2 |
| P-17 | Clasificación de la reparación (Simple, Intermedia o Compleja) en Gestión RT | Equipos RT | Confirmar con el negocio |
| P-18 | Identificador provisional en la continuación de un reclamo de garantía | Ingreso | Sin decidir |
| P-19 | Autorización de un trabajo de Recepción cuyo precio define otro rol | Autorización | **Resuelto por el PO el 20/12/2026 (DEC-AJ-98, con P-50), que modifica su decisión del 17/12/2026 (DEC-AJ-97):** un trabajo sin precio, sin importar quién lo agrega ni cuándo, queda autorizado al definirse su precio, sin la autorización del cliente. El 21/12 el PO confirmó que también aplica a las Órdenes anteriores pendientes al modificar, redefinir o determinar el precio. Commit local `57870ba` (spec `60d3411`), sin publicar. Ver la sección P-50 |
| P-20 | Canal de la aceptación de un trabajo que Recepción agrega después de crear la Orden | Autorización | Sin decidir |
| P-21 | Cambios posteriores a la finalización: comprobante de autorización o versión nueva del comprobante de ingreso, y cola tras autorizar trabajos del Taller | Documentos | Sin decidir |
| P-22 | Listado de origen aprobado de las variantes de cada Tipo de Reparación | Catálogo de reparaciones | Resuelto: matriz aprobada (iteración 2, 18 combinaciones) |
| P-23 | Listado completo de módulos Multimarca y catálogos Multimarca de baterías y demás piezas | Catálogo de reparaciones | Falta el listado |
| P-24 | Precios, puntajes, garantías particulares e insumos por Tipo + Variante (segunda carga) | Catálogo de reparaciones | Faltan los valores |
| P-25 | Tipos de reparación anteriores, sin clasificar: desactivarlos o vincularlos a un Tipo + Variante | Catálogo de reparaciones | Plan propuesto, pendiente de aprobación |
| P-26 | Excluir las compatibilidades Apple que no correspondan (por ejemplo, Botón home en los iPhone sin botón) | Catálogo de reparaciones | Sin revisar |
| P-27 | Identidad visual de los comprobantes: logo oficial, valor oficial del violeta y remito de referencia | Documentos | Falta el material del negocio |
| P-28 | Datos de la empresa en el UAT (razón social, CUIT, domicilio, teléfono, email, horario y pie) | Documentos | Faltan los datos |
| P-29 | Corregir el ingreso de una Orden de Equipo RT creada sin observación | Equipos RT | Resuelto por DEC-AJ-49; implementado en local |
| P-30 | Archivos «Pedidos para sistema - Hoja 1.csv» e «INVENTARIO_30_11_2026.pdf»: tabla maestra y conciliación (DEC-AJ-57) | Catálogo de productos | Faltan los archivos; la herramienta está lista |
| P-31 | Aprobar las compatibilidades compartidas pendientes (Motorola G60…, Samsung A13…, cámara iPhone 13 Pro) | Catálogo de productos | Pendiente de revisión física |
| P-32 | Descuentos de Insumos y Herramientas | Inventario | Funcionalidad futura (fuera de DEC-AJ-54) |
| P-33 | Ejecutar VAL-41 en un entorno real (respaldo, inventario, autorización) | Catálogo de productos | Sin autorizar |
| P-34 | Ocultar en «Repuestos necesarios» los repuestos específicos con marca o compatibilidades pendientes | Tipos de reparación | Resuelto el 01/12/2026: se retiraron los repuestos específicos de la configuración (sin cambios de backend) |
| P-35 | Nombre completo del Tipo de Reparación en el selector de reparaciones adicionales | Órdenes | Publicado en el UAT el 01/12/2026 (`536ff4e`, `dpl_BaDrGEkcQgA5CmYpjh44MQqV4yzk`) |
| P-36 | Precios de reparación Apple por modelo: carga de la matriz del negocio en el UAT | Precios | **292 precios cargados en el UAT** el 02/12/2026 UTC (importación `7318108c…`), verificados ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 20). Siguen sin precio, pendientes de decisión comercial, **38 registros** (D2 a D4, D6 y la fila «12 - 13 MINI») |
| P-37 | Pestaña «Precios»: matriz editable de precios por modelo | Precios | **COMPLETADO EN UAT — VALIDACIÓN FUNCIONAL APROBADA** (02/12/2026). Matriz `5a2f7f3`, orden de la planilla `95d9b60` y navegación `a3ae3d7`. Backend `rt-rma-uat-api-00052-gev`, frontend `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 21 a 23.2). Siguen aparte P-38, P-39 y los 38 registros de P-36 |
| P-38 | Prueba controlada de guardado real desde la matriz de precios (vista previa, huella, auditoría y vuelta atrás con el editor individual) | Precios | Pendiente, antes de producción; con autorización y un precio acordado |
| P-39 | Matriz de precios para Multimarca (el alcance ya está parametrizado en `matrizDePrecios.ts`) | Precios | Pendiente: definir el orden, las particularidades y la importación de Multimarca (D-13.2, D-58.3) |
| P-40 | Interfaz de la conciliación de inventario difícil de interpretar (UX) | Inventario | Publicado en el UAT el 09/12/2026 (UTC), solo frontend; pendiente la aprobación funcional del PO desde el navegador |
| P-41 | Ajustes del UAT, entrega 1: REQ001 (anular), REQ003 (Historial), REQ005 (cliente), REQ010 (Compras) y REQ011 (precio) | Órdenes y Compras | Integrado en `mvp-v2` y publicado en el UAT el 09/12/2026 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 26.7). Entrega 1.1 (REQ001.1, 005.1 y 010.1): integrada (PR #3) y publicada en el UAT el 09/12/2026 (sección 27.6). **Pendiente de la aprobación funcional del PO en el UAT** |
| P-42 | Ajustes del UAT, entrega 2: REQ007 (alta en una pantalla), REQ004 (Orden de Recepción), REQ002 (PIN) y REQ006 (repuestos fuera de la configuración); D6 solo analizado | Órdenes, Documentos y Taller | Aprobado por el PO el 10/12/2026 (D6 sigue pendiente). Publicado en el UAT el 10/12/2026 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 28.7). **Pendiente la aprobación funcional del PO** |
| P-43 | REQ012: el Técnico crea las Órdenes de Equipos RT y define sus trabajos (permiso «Crear Órdenes de Equipos RT», separado del de clientes externos); la Orden entra sola a la cola al habilitarse | Equipos RT, Órdenes y Roles y permisos | Aprobado por el PO el 10/12/2026 (DEC-AJ-87), aprobada su implementación el 11/12/2026 y ampliado el 11/12/2026 con el ingreso automático a la cola. **PUBLICADO EN UAT el 12/12/2026 — PENDIENTE DE APROBACIÓN FUNCIONAL DEL PO** (backend `00071-wow`, `e7a399c`; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 29.6 y 29.7) |
| P-44 | REQ021: el Técnico actualiza Equipos RT desde Gestión RT (sincronización a pedido) | Equipos RT y Roles y permisos | **CONFIGURADO EN UAT — PENDIENTE DE VALIDACIÓN FUNCIONAL DEL PO.** Aprobado el 12/12/2026 (DEC-RT-05 ampliada); el operador incorporó al Técnico a `PRODUCTOS_RT_SINCRONIZAR` en el UAT el 12/12/2026. Sin desarrollo ni despliegue |
| P-45 | Entrega 1 de Recepción: REQ007.1 y 007.2 (orden de los campos), REQ007.4 (sin seña en el alta), REQ002.1 (PIN visible) y REQ016 (WhatsApp de confirmación) | Órdenes y Documentos | **PUBLICADO EN UAT (14/12/2026) — PENDIENTE DE APROBACIÓN FUNCIONAL DEL PO.** Commit `7a2dc24`, integrado en `mvp-v2` (`d0073d0`, PR #8). DEC-AJ-88 y DEC-AJ-85 modificada. Solo frontend; sin migración |
| P-46 | Entrega 2 de Recepción: REQ013 con REQ014 (buscador de clientes y equipos por DNI, nombre o IMEI) | Órdenes | **PUBLICADO EN UAT (14/12/2026) — PENDIENTE DE APROBACIÓN FUNCIONAL DEL PO.** Commit `cae7349`, integrado en `mvp-v2` (`d0073d0`, PR #8). DEC-AJ-89. Backend y frontend; sin migración |
| P-47 | Entrega 3 de Recepción: REQ017 (corrección de falla, estado físico y observaciones hasta la entrega; aviso de Orden de Recepción desactualizada), REQ007.5 (origen predeterminado) y REQ020 (vista global de movimientos y cambios del catálogo); REQ018 y REQ019 por configuración | Órdenes, Documentos e Inventario | **ALCANCE APROBADO POR EL PO (15/12/2026, con precisiones); COMMITEADO EN LOCAL, SIN PUSH NI PUBLICACIÓN — PENDIENTE DE AUTORIZACIÓN PARA PUBLICAR E INTEGRAR.** Rama `feat/recepcion-e3`: `2ca80ad` (REQ020), `26108c4` (REQ007.5), `fbc2e29` (REQ017). DEC-AJ-90 a 92 (`rt-rma-app` `spec/recepcion-e3` `e98d166`). Migración `20261215000100` (solo reemplaza una función de trigger). Despliegue preparado: `DESPLIEGUE_UAT.md` §31 |
| P-50 | REQ007.6 — Precio no obligatorio en Nueva Orden | Órdenes y Precios | **PUBLICADO EN LA RAMA (PR #13, sin integrar); REVISIÓN DEL 20/12 Y CIERRE APROBADOS POR EL PO EL 21/12/2026, INTEGRADO EN `mvp-v2` EL 24/12/2026 (`0456be1`, PR #13; spec `60d3411`), SIN DESPLEGAR.** Rama `feat/p50-precio-pendiente`; DEC-AJ-96 y DEC-AJ-98 (reemplaza a DEC-AJ-97 y resuelve P-19: la autorización del cliente deja de ser una etapa bloqueante); migraciones `20261217000100` y `20261220000100` (aplicadas solo en PostgreSQL local). Cierre conjunto con REQ023 en esos commits; la regularización (opción B) está preparada y no se ejecutó. Pendiente: migraciones remotas, despliegue y la regularización, con autorización. Ver la sección P-50 |
| P-51 | REQ023 — Edición de Órdenes entregadas con override administrativo | Órdenes, Cobros, Inventario, Garantías y Documentos | **APROBADO FUNCIONALMENTE POR EL PO EL 21/12/2026; CONTROLES DE CIERRE RESUELTOS; INTEGRADO EN `mvp-v2` EL 24/12/2026 (`0456be1`, PR #13; spec `60d3411`), SIN DESPLEGAR.** DEC-AJ-99; rama `feat/p50-precio-pendiente`, junto con el cierre de P-50; migraciones `20261221000100`, `0200` y `0300` (solo PostgreSQL local; 78 migraciones y 94 tablas). Pendiente: migraciones remotas y despliegue en dos etapas, con autorización. Ver la sección P-51 |
| P-52 | Indicador de consumo por insumo del reporte operativo con consumos por corrección y devoluciones | Reportes e Inventario | **PENDIENTE DE REVISIÓN, FUERA DE ESTA ITERACIÓN (registrado por el PO el 24/12/2026).** Hoy suma solo los `CONSUMO`. Ver la sección P-52 |
| P-53 | REQ024 — Indicador «Es una garantía» | Órdenes y Reportes | **IMPLEMENTADO EN LOCAL (`feat/pen-reunion-2212`, 28/12/2026; cierre técnico del 29/12/2026; cierre aprobado el 30/12/2026), COMMITS LOCALES SIN PUSH NI DESPLIEGUE.** Indicador informativo, sin origen nuevo (DEC-AJ-100). Ver la sección «P-53 a P-56» |
| P-54 | REQ025 — Reclasificar una Orden de Garantía RMA como Cliente Externo | Órdenes, Cobros, Garantías, Documentos y Reportes | **IMPLEMENTADO EN LOCAL (`feat/pen-reunion-2212`, 28/12/2026; cierre técnico del 29/12/2026; cierre aprobado el 30/12/2026), COMMITS LOCALES SIN PUSH NI DESPLIEGUE.** Misma Orden, después de la revisión técnica y antes de ejecutar (DEC-AJ-101). Ver la sección «P-53 a P-56» |
| P-55 | REQ026 — Firma del comprobante de entrega con nombre predeterminado editable | Documentos | **POSTERGADO POR EL PO (28/12/2026). SIN IMPLEMENTAR.** Pendiente ABI-62 en `rt-rma-app`; DEC-AJ-102 reservada. Ver la sección «P-53 a P-56» |
| P-56 | REQ027 — PIN en la impresión del comprobante de ingreso | Documentos y Seguridad | **IMPLEMENTADO EN LOCAL (`feat/pen-reunion-2212`, 28/12/2026; cierre técnico del 29/12/2026; cierre aprobado el 30/12/2026), COMMITS LOCALES SIN PUSH NI DESPLIEGUE.** DEC-AJ-103, modifica DEC-AJ-85 (3). Ver la sección «P-53 a P-56» |

## P-01. Buscador técnico para RT_INTERNO

**Decidido.** El alta de equipos internos usará el mismo buscador del catálogo técnico que el alta de Cliente Externo. Las validaciones dependen del origen de la Orden:

| Origen | Capacidad (GB) | Color |
|---|---|---|
| CLIENTE_EXTERNO | Opcional | Opcional |
| RT_INTERNO | **Obligatoria** | **Obligatorio** |
| RMA_GARANTIA_REPARACION | Se conserva la de la Orden original | Se conserva el de la Orden original |

Marca, modelo y variante salen del modelo técnico, que es compartido. Capacidad y color son del equipo físico.

**Hoy.**

- El formulario RT_INTERNO pide marca y modelo a mano y no pide GB ni color.
- El backend tampoco los exige: un alta RT sin GB ni color se acepta, y nunca se exigió.
- La API no recibe la capacidad: no hay forma de cargarla, ni en Cliente Externo.
- Al corregir el equipo eligiendo un modelo del catálogo o cargándolo a mano, la capacidad que tenía la Orden se pierde. Esto afecta también a una Orden RMA que la había copiado de su Orden original.

**Falta.**

1. Aceptar `capacidad` en el alta y la corrección, y conservarla al elegir un modelo, igual que el color.
2. Validar en el backend GB y color obligatorios para RT_INTERNO.
3. Usar el buscador y los campos de GB y color en el formulario RT_INTERNO.

Los pasos 2 y 3 tienen que entrar juntos: si la validación llega antes, el alta RT deja de funcionar.

## P-02. Números de modelo del fabricante

**Decidido.** `numeros_modelo` (por ejemplo «A2849») se carga de a poco, solo con información verificada. El buscador ya los usa cuando existen.

**Hoy.** Está vacío en los 36 modelos de `app/backend/app/datos/modelos_equipo.json`. El `tp_number` de Ventas no es un número de modelo del fabricante y no se usa para esto.

**Falta.** Una fuente verificada. Se cargan en el JSON y regenerar el catálogo los conserva (`app/backend/scripts/generar_modelos_equipo.py`).

## P-03. Modelos de la línea iPhone 18

**Decidido.** La línea queda fuera del catálogo técnico hasta verificar sus denominaciones y variantes comerciales. No se borra del catálogo de Ventas.

**Hoy.** El generador la excluye (`MODELOS_EXCLUIDOS`). En la exportación de Ventas del 21/10/2026 son 420 filas con las variantes Estándar, Pro, Pro Max, Air, E y Duo, más dos filas sin número de modelo («iPhone 18 Pro 256GB» y «iPhone 18 Pro Max 256GB»). Mientras tanto, un iPhone 18 se puede cargar a mano.

**Desde DEC-AJ-12 y 13** (implementado en local, `f3a216b` y `1e8a642`), Administración puede dar de alta un modelo en Configuración → Modelos de equipo y cargar sus precios en la grilla del tipo o con la importación de precios, sin esperar la exportación de Ventas.

**Falta.** Decidir si la línea se da de alta así o con la exportación, y validar los nombres. Por la exportación: quitarla de `MODELOS_EXCLUIDOS` y regenerar: los modelos existentes conservan sus IDs. La iteración de UX de Recepción (DEC-UX-01, 16/11/2026) confirmó que el mismo mecanismo completa también los modelos que Ventas agregó después del 21/10 o nunca vendió: hace falta una exportación nueva de Ventas (pendiente ABI-43 en `business/`; detalle en [`ux-recepcion.md`](ux-recepcion.md), UX-01).

## P-04. Garantía de 180 días en los Términos y Condiciones

**Resuelto por DEC-AJ-09 (23/11/2026).** El apartado 1 de los Términos y Condiciones decía «una garantía de seis meses (180 días de corrido)», transcripto de la hoja de Rosario Tecno sin validar. Ya no hay un plazo fijo: los términos remiten a la garantía de cada trabajo que figura en el comprobante, con su plazo y su vencimiento, contada desde la entrega. Las reglas de garantía no cambian (90 o 30 días según el check-in de entrega, con ajuste manual).

**Implementado en local** (`feat/ajustes-funcionales-uat`, bloque 4: `d657ca5`, `0552bbd` y `89a3e6a`). Los términos son versionados y los administra Administración desde Configuración; la migración `20261123000300` carga la versión 2 con este cambio, y cada comprobante conserva la versión que usó. Los comprobantes emitidos antes se siguen imprimiendo con el texto anterior. Detalle: [`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 10.3.

## P-05. Cláusulas sobre el retiro por terceros

**Resuelto por DEC-AJ-09 (23/11/2026).** El apartado 15 anulaba la garantía si retiraba el equipo una persona distinta del titular, y el 14 exigía entregarlo a quien lo dejó. Ahora la entrega pregunta «¿Retira otra persona?»: si es Sí, se piden nombre, apellido y teléfono, sin vínculo, DNI ni otra identificación. Que retire otra persona no modifica ni anula la garantía. Quién retiró queda en la Orden y en el comprobante.

**Implementado en local** (`feat/ajustes-funcionales-uat`, bloque 2: `b23732f` y `f51ce94`). Los dos apartados se quitaron de los términos, también de la versión 2. Detalle: [`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 10.1.

## P-06. Override por falta de stock

Registrado el 29/10/2026. En el UAT el stock inicial de baterías es chico y las reparaciones quedaban bloqueadas.

**Decidido.** Cualquier usuario puede forzar un Detalle bloqueado por falta de stock, sin que el inventario quede en negativo:

1. Lo autorizan Recepción, Técnico, Coordinación RMA y Administración, siempre con motivo y confirmando el impacto en el stock. Nunca es automático.
2. Con override se reserva solo lo realmente disponible, sin usar reservas de otras Órdenes.
3. El Detalle se puede ejecutar y terminar aunque no haya stock suficiente.
4. Se descuenta a lo sumo lo reservado y existente. Lo que se usó de más no genera movimiento ni queda pendiente: no se descuenta cuando ingresa mercadería.
5. Una redefinición del Detalle sigue anulando el override.

**Cómo queda registrado**, todo en el historial de la Orden y asociado al Detalle:

| Momento | Paso | Qué dice |
|---|---|---|
| Autorización | ACC-REP-049 | Usuario, fecha, motivo y, por insumo: requerido, disponible, se reserva y faltante |
| Inicio de la reparación | PROC-REP-185 | Si falta stock: «Reserva parcial por override, sin stock para el resto: INS-x reservado 1 de 3» |
| Fin de la reparación | PROC-REP-210 | Si se usó más de lo reservado: «Utilizado sin respaldo de stock (override): INS-x utilizado 3, descontado 1, sin respaldo 2» |

La Ejecución conserva lo que el técnico informó como utilizado; los movimientos de inventario, solo lo que se descontó.

**Diferencia con la especificación.** BR-REP-003 de la V1.4 limita el override al Coordinador RMA y acepta que la reserva exceda el disponible y que el consumo deje el stock físico en negativo. El MVP ya no hace ninguna de las dos cosas.

**Falta.**

1. Actualizar BR-REP-003 (y lo que la referencie en `rt-rma-app`) con esta regla.
2. Si en la realidad se usó una pieza que no estaba cargada en el sistema, el conteo físico va a diferir del sistema. Se corrige con un ajuste de inventario; definir si hace falta un procedimiento.
3. Sigue existiendo, fuera del override, un caso de stock negativo: el consumo de una reserva propia después de un ajuste manual que dejó el físico por debajo de lo reservado. No se cambió.

## P-07. Jerarquía y compatibilidad de insumos

Registrado el 19/11/2026 (Configuración v2): organizar los insumos por categorías y registrar su compatibilidad con varios modelos de equipo.

**Resuelto por DEC-AJ-14 (23/11/2026) e implementado en local** (`108840e`, `1bfe356`, `508cbaa` y `7fc4114`). Cada insumo es un SKU real con categoría y subcategoría, fabricante, variante y modelos compatibles (sin modelos, universal); el tipo declara sus insumos necesarios por categoría y la pieza concreta se elige antes de reservar. Detalle: [`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), secciones 11.6 y 11.7. Lo que quedó afuera está en P-12 a P-15.

## P-08. Apartados 6 y 18 de los Términos y Condiciones

Registrado el 23/11/2026 (bloque 4 de los ajustes funcionales). **Pendiente de revisión del negocio, sin decidir.**

- **Apartado 6:** dice que los equipos que ingresan apagados no cuentan con garantía. Puede no coincidir con la regla vigente: sin check-in, el trabajo igual tiene garantía de 30 días.
- **Apartado 18:** cuenta sus plazos desde la notificación al cliente, que desde DEC-AJ-03 es opcional.

**Hoy.** Los dos apartados siguen igual en la versión 2 de los términos.

**Falta.** Que el negocio revise la redacción. Si cambia, se publica una versión nueva desde Configuración, sin cambiar código; si cambia una regla, se decide antes en `rt-rma-app`.

## P-09 a P-16. Seguimiento de la iteración 2 de los ajustes funcionales

Registrado el 24/11/2026. Lo implementado está en local (`feat/ajustes-funcionales-uat`); el detalle técnico, en [`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), secciones 11.2 a 11.7. Ninguno bloquea la validación manual.

- **P-09. Motivo del ajuste comercial:** desde DEC-AJ-10 (D-10.5) ya no se imprime en los comprobantes nuevos (el PDF lo imprimía); queda en el registro interno. Confirmar con el negocio.
- **P-10. Revertir un retiro:** quitar un ajuste no se revierte; para volver a un ajuste quitado por error se aplica de nuevo. Decidir si alcanza.
- **P-11. Tope del importe fijo:** un ajuste de importe fijo mayor que su base (por ejemplo, después de bajar el precio en una redefinición) solo se rechaza al revertir o corregir; al aplicar rige la regla anterior. Decidir si se controla también al aplicar o al redefinir.
- **P-12. Pieza preferida:** no hay marca de pieza preferida por requisito ni sugerencia de un SKU en Compras para los trabajos sin pieza elegida; DEC-AJ-14 no lo pide.
- **P-13. Importación de la clasificación:** la categoría, el fabricante y la compatibilidad se cargan de a un insumo, con el filtro «Sin clasificar». Decidir si hace falta importarla antes de clasificar el stock real.
- **P-14. Reportes:** no hay consumo por categoría de insumo, y los reportes no distinguen el origen del precio (catálogo, manual, pendiente u «Otros») ni el modelo de la copia.
- **P-15. Stock mínimo por categoría y modelo:** el mínimo es por SKU (D-14.5); uno por categoría y modelo queda para después.
- **P-16. Precios multimarca:** la importación acepta solo modelos Apple (D-13.2). Definir sus particularidades antes de extenderla.

## P-17 y P-18. Seguimiento de la iteración 3 de los ajustes funcionales

- **P-17. Clasificación en Equipos RT:** la pantalla muestra «Simple», «Intermedia» o «Compleja» solo si `producto_tipo_reparacion` de Gestión RT trae exactamente una de esas; si no, muestra su texto (DEC-AJ-20). Confirmar qué informa Gestión RT en esa columna y, si la clasificación está en otra, decidir si se copia (cambia el contrato de las 13 columnas).
- **P-18. Provisional en una continuación:** continuar un reclamo de garantía crea una identidad nueva del equipo, que no hereda el identificador provisional (es único). Si el equipo no tenía IMEI, la Orden nueva se reconoce por la Orden origen. Decidir si se genera otro o se reutiliza la identidad.

## P-19 y P-20. Seguimiento de las correcciones VAL-12 a VAL-16

- **P-19. Precio definido por otro rol:** un trabajo de Recepción sin precio quedaba autorizado cuando se definía su precio (DEC-AJ-23), aunque lo definiera Coordinación o Administración con un precio manual. Primero se resolvió el 17/12/2026 con DEC-AJ-97: definir el precio dejaba el trabajo pendiente de la autorización del cliente. **El PO modificó esa decisión el 20/12/2026 (DEC-AJ-98), antes de integrarla:** al definirse el precio el trabajo queda autorizado, sin la autorización del cliente, sea cual sea el rol que lo define y el momento en que se agregó. El cierre conjunto con REQ023 (20/12/2026) completa la transición: regularización preparada, bandeja y etapa retiradas cuando quedan vacías (sección P-50).
- **P-20. Canal de la aceptación:** la autorización automática de un trabajo de Recepción no guarda canal (no hubo una respuesta aparte). Si se quiere saber por dónde aceptó el cliente un trabajo agregado después de crear la Orden (por ejemplo, por WhatsApp), habría que pedirlo al agregarlo.

## P-21. Seguimiento del flujo de ingreso (VAL-17 y VAL-18)

- **P-22 a P-26. Catálogo de reparaciones:** ver [`catalogo-reparaciones.md`](catalogo-reparaciones.md), secciones 6, 11 y 12.
- **P-21. Después de finalizar:** finalizar la definición emite el comprobante de ingreso y encola (DEC-AJ-27). Los cambios posteriores (un trabajo que Recepción agrega con la carga cerrada, o uno del Taller que Recepción autoriza) siguen con el comprobante de autorización como paso recomendado, y una Orden cuyos trabajos definió solo el Taller queda habilitada sin entrar sola a la cola al autorizarlos. Decidir si esos cambios también emiten una versión nueva del comprobante de ingreso y si esa autorización encola.

## P-27 a P-29. Seguimiento de VAL-39 y VAL-40

- **P-27. Identidad visual (DEC-AJ-50):** la cabecera institucional usa negro y blanco con un solo acento, el violeta institucional (pedido del 30/11/2026, en lugar del naranja), centralizado en `core/marca.py` y `marca.ts`. En el repositorio no hay un logo oficial ni un manual de marca. Mientras tanto:
  - el logo es el nombre de la empresa en tipografía, sin isotipo inventado;
  - el violeta (`#6D28D9`) es provisional.

  Falta:
  - el logo oficial, en PNG con fondo transparente o en JPEG, de buena resolución. Se deja en `app/backend/app/datos/marca/logo.png` y en `app/frontend/public/marca/`, completando `LOGO_URL` en `marca.ts`;
  - el valor oficial del violeta;
  - el remito de referencia «OV - 15680 … V11», que no estuvo disponible. No se tomó nada de él. La comparación queda pendiente hasta recibirlo.

  Las muestras para aprobar están fuera del repositorio, en `C:\Users\isma_\repositorios-rt\muestras-comprobantes-val40\`, con su README y el script que las genera. Una Orden de Equipo RT no emite comprobantes en el flujo actual: su muestra es ilustrativa.

  No se debe ampliar un logo chico o pixelado extraído de un PDF.
- **P-28. Datos de la empresa:** el UAT tiene solo el nombre («Rosario Tecno»). La cabecera muestra la razón social, el CUIT, el domicilio, el teléfono, el email y el horario solo si están cargados. Los carga Administración en Configuración → Empresa (DEC-AJ-09), sin desplegar. Los documentos ya emitidos conservan los datos que copiaron.
- **P-29. Corrección del ingreso sin observación:** con VAL-39 una Orden de Equipo RT puede crearse sin observación. Pero «Corregir los datos del ingreso» sigue exigiendo ese texto para guardar: el botón queda deshabilitado y la API pide `falla_reportada` no vacía. **Resuelto el 30/11/2026** (DEC-AJ-49, `f9bfcc6`): en una Orden de Equipo RT la corrección también se guarda sin observación. En Cliente Externo y Garantía RMA sigue siendo obligatoria, con la misma respuesta que antes.

## P-34 y P-35. Seguimiento de «Repuestos necesarios» (01/12/2026)

- **P-34. Repuestos específicos con compatibilidades pendientes:** el selector de «Repuestos necesarios» ofrece como repuesto específico todo Repuesto activo sin modelos compatibles aprobados. Incluye los dos Face ID (INS-120 e INS-130), que tienen marca Apple y compatibilidades solo PENDIENTE; el backend los rechaza al guardar («solo sirve para algunos modelos»). Ocultarlos necesitaba un cambio aditivo del backend: agregar la marca y los modelos pendientes a `GET /api/admin/repair-types/supplies`. Ver [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 17. **Resuelto el 01/12/2026 sin cambiar el backend:** por decisión del negocio, los requisitos de un Tipo de Reparación son solo por categoría de Repuestos (categoría y cantidad), y el repuesto concreto se elige en cada trabajo, con la compatibilidad, la disponibilidad y las reglas de reserva y consumo de siempre. La configuración ya no ofrece ningún SKU (tampoco INS-120 ni INS-130) y rechaza uno nuevo. Los repuestos específicos que un Tipo ya tenía se muestran de solo lectura y se conservan sin cambios (en el UAT no hay ninguno). La API sigue aceptando un repuesto específico universal; eso solo es posible llamándola directamente con TIPO_REPARACION_EDITAR. Ver [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 18.
- **P-35. Selector de reparaciones adicionales:** debe mostrar el nombre completo del Tipo de Reparación (pedido del 01/12/2026). **Publicado en el UAT el 01/12/2026** (`536ff4e`, `dpl_BaDrGEkcQgA5CmYpjh44MQqV4yzk`): cada opción de los selectores de trabajos de la Orden dice «Tipo — Variante — precio o su estado», con los nombres del catálogo. Ver [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 19.

## P-36. Precios de reparación Apple: diagnóstico y decisiones pendientes (01/12/2026)

**Pedido:** preparar la carga masiva de los precios de reparación por modelo Apple y Tipo de Reparación en el UAT, desde la matriz del negocio. No se cargó ningún precio y no se cambió código.

**Lo que ya existe y no cambia:**

- **Precio:** DEC-AJ-12. Rige el precio del Tipo + Variante para el modelo de la Orden (`precio_tipo_modelo`), sin un precio genérico de respaldo. Sin precio para el modelo, el trabajo lleva un precio manual con motivo (permiso `PRECIO_MANUAL`, Coordinación RMA y Administración) o queda «Precio pendiente». En Cliente Externo, «Precio pendiente» bloquea el comprobante de ingreso y la autorización del cliente.
- **Histórico:** cada versión del trabajo copia nombre, modelo, precio y origen (`CATALOGO_MODELO`, `MANUAL`, `PENDIENTE`, …). Importar o editar precios no cambia las Órdenes.
- **Importación:** DEC-AJ-13 (Configuración → Importar precios, permiso `PRECIOS_GESTIONAR`, Administración). Recibe una matriz por códigos `MOD-…` × `TR-…`. Hace vista previa, aplicación todo o nada, revalidación en el servidor, auditoría con un identificador común y detección de duplicados. Es idempotente: un precio igual al vigente no se escribe. Una celda vacía no cambia nada.
- **Pruebas focalizadas del 01/12/2026:** backend 70/70 (`test_importacion_precios.py` y `test_precio_por_modelo.py`), frontend 15/15, y PostgreSQL local 9/9 (importación y precio histórico).

**UAT (solo lectura, 01/12/2026):**

- 0 precios por modelo, 0 importaciones y 36 modelos Apple (MOD-0001 a MOD-0036).
- 17 combinaciones importables (Apple y Apple-express): TR-010, TR-011, TR-013, TR-015 a TR-026, TR-028 y TR-030. Multimarca y TR-OTROS no se importan.
- 433 compatibilidades activas: 27 modelos por combinación y Botón home en uno solo.
- Las Órdenes tienen 5 trabajos con precio manual y 1 «Otros»: no cambian.

**El importador frente a la matriz del negocio** (sonda local con valores ficticios):

- CONSULTAR, NO HAY, falta y «-» son errores. Uno solo bloquea toda la importación, pero nunca se convierte en 0.
- Un 0 se importa como precio $ 0, con solo un aviso.
- Los nombres de modelo y las filas agrupadas se rechazan: se necesitan los códigos.
- **No se valida la compatibilidad:** un precio de un modelo sin compatibilidad activa se guarda, pero el trabajo no se ofrece para ese modelo. Tampoco se crea ninguna compatibilidad.
- La pantalla no tiene un estado comercial del precio: sin precio dice «Sin precio para este modelo», nunca «CONSULTAR» ni «NO HAY».

**Inconsistencias del catálogo del UAT:**

- Hay 9 modelos Apple sin ninguna compatibilidad: iPhone 8, 16e, 17, 17e, 17 Air, 17 Pro, 17 Pro Max, SE 2020 y SE 2022.
- Falta el iPhone 16 Plus en `modelo_equipo`.
- Botón home es compatible solo con el iPhone 8 Plus, no con el 8 ni los SE.
- Hay tres Tipos de limpieza que se superponen: CR-006 Limpieza externa, CR-007 Limpieza interna y CR-017 Limpieza y mantenimiento. Siguen separados hasta confirmar su correspondencia.
- Hay tres Tipos de cámara (principal, frontal y vidrio de cámara). Una columna «Cambio de cámara» necesita una correspondencia explícita.
- Apple-express existe solo en Cambio de batería (TR-011).

**Decisiones pendientes del negocio:**

| N.º | Decisión |
|---|---|
| D1 | Acceso a la matriz Apple original (archivo o enlace), sin editar. No se reconstruyen valores desde ejemplos. **Resuelta el 01/12/2026:** pestaña «Precios APPLE» de la hoja de Google del negocio (el enlace no se guarda en el repositorio) |
| D2 | CONSULTAR y falta: ¿alcanza con «sin precio de catálogo» (precio manual autorizado o pendiente, ya implementado) o la pantalla tiene que decir «CONSULTAR»? |
| D3 | NO HAY: ¿falta de repuesto o reparación no ofrecida para ese modelo? Si es lo segundo, ¿se desactiva esa compatibilidad? |
| D4 | Precio 0: ¿es un precio real (por ejemplo, un diagnóstico sin cargo) o falta? |
| D5 | Columnas ambiguas: a qué `TR` va cada columna de limpieza, de cámara y de batería (Apple o Apple-express). **Resuelta el 01/12/2026** (ver «Matriz real») |
| D6 | Modelos sin compatibilidad, iPhone 16 Plus y Botón home: ¿se completan antes de importar o esos precios quedan afuera? **En parte resuelta el 01/12/2026:** los modelos que no están en la matriz quedan sin precio y no se crean modelos ni compatibilidades. Falta decidir si se completan después |
| D7 | Formato de los importes de la hoja ($67,800 y $38,400.00, con coma de miles). **Resuelta el 01/12/2026:** lectura explícita «miles-coma» en la herramienta, con el importe visible del CSV, sin inferir decimales ocultos y conservando el valor original |

**Matriz real (01/12/2026):**

- **Fuente:** la pestaña «Precios APPLE», exportada como CSV sin editar, con su huella SHA-256 registrada. Está en `datos-catalogo/precios_apple/entrada/`, fuera del repositorio. Tiene 26 filas de modelos y 15 columnas de reparaciones: 390 celdas.
- **Contenido:**
  - 301 precios;
  - 19 NO HAY, 16 NO TIENEN (Botón home), 6 falta, 2 CONSULTAR y 2 en $0.00;
  - 44 celdas vacías.
- **Correspondencias:**
  - 25 modelos y 12 columnas con coincidencia exacta, única y verificable, confirmados.
  - Además, por decisión del negocio: CAMBIO DE BATERIA → TR-010, CAMBIO DE BATERIA EXPRESS → TR-011 y «FLEW BOTON VOLUMEN» (error de tipeo) → TR-024.
  - Las columnas Q y R, sin encabezado, se ignoran. Su contenido queda en `celdas_ignoradas.csv`: una nota de cotizaciones faltantes y dos importes en la fila del iPhone 14.
  - La fila agrupada «IPHONE 12 - 13 MINI» queda pendiente.
  - TR-028 Diagnóstico y TR-030 Limpieza y mantenimiento no tienen columna: no se les asigna precio.
- **Resultado:**
  - **292 precios listos para cargar** (`IMPORTABLE`), de 25 modelos y 15 Tipos. Todos tienen compatibilidad activa.
  - La vista previa del importador da 292 nuevos y 0 errores.
  - Comprobación aparte: cada precio coincide con su valor original.
  - 38 requieren decisión:
    - 19 NO HAY (D3);
    - 6 falta y 2 CONSULTAR (D2);
    - 2 en cero (D4);
    - 9 precios de la fila agrupada.
  - 60 quedan sin efecto: 44 vacías y 16 NO TIENEN de modelos sin Botón home.
- Las salidas están en `datos-catalogo/precios_apple/normalizacion_20261201/`. No se cargó nada en el UAT.
- **Acceso a la hoja:** la exportación funcionó sin iniciar sesión, así que la hoja se puede leer con el enlace. Otras pestañas tienen datos de clientes (IMEI, nombres y teléfonos). Conviene restringir el acceso.

**Preparado:** la herramienta [`herramientas/precios_apple`](../herramientas/precios_apple/README.md), sin cambiar backend, frontend ni base.

- Normaliza la matriz con las reglas del importador y separa lo importable de lo que requiere decisión.
- Escribe la matriz por códigos y la verifica con la vista previa del importador.
- La tabla conserva modelo y `MOD`, Tipo, Variante y `TR`, valor original, precio, estado comercial, compatibilidad activa, estado de validación y motivo.
- Las correspondencias ambiguas quedan pendientes hasta que el negocio las confirme.
- Lee los importes con las reglas del importador o, si se elige, con el formato «miles-coma» de la hoja del negocio (D7), siempre conservando el valor original.
- Pruebas con datos ficticios: 47/47.
- Instantánea del catálogo del UAT (solo lectura) en `datos-catalogo/precios_apple/entrada/`, fuera del repositorio.

**Cambios que dependen de las decisiones (sin hacer):**

- **Si CONSULTAR y NO HAY pueden quedar como «sin precio»:** ajustes del importador sin migración, con una decisión nueva en `rt-rma-app`:
  - un precio fuera de las compatibilidades es un aviso o un error;
  - un 0 es un error salvo confirmación;
  - un mensaje más claro para «-».
- **Si la pantalla tiene que mostrar CONSULTAR o NO HAY:** una decisión nueva en `rt-rma-app` (amplía DEC-AJ-12 y DEC-AJ-13) y, después:
  - una migración con un estado comercial en `precio_tipo_modelo`;
  - los cambios de API y frontend;
  - qué permite el workflow en cada estado.

**Carga preparada (01/12/2026):**

- Matriz exportada de nuevo, sin diferencias.
- Catálogo sin cambios.
- Siguen exactamente 292 importables, todos nuevos, verificados contra la base del UAT.
- Respaldo `uat/20261202T000627Z`, ensayado.
- Falta la vista previa en la aplicación y la autorización para aplicar.

**Carga aplicada (02/12/2026, 00:52 UTC):** importación `7318108c-0019-46dd-a8b0-5e88305b96a9`. Resultado:

- 292 altas y 0 modificaciones;
- exactamente los pares e importes aprobados, todos con compatibilidad activa;
- ninguno de los 38 registros pendientes;
- las Órdenes, idénticas por huella;
- una nueva vista previa da 0 cambios.

Ver [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 20.

**Antes:** revisar con el negocio `requieren_decision.csv` (D2 a D4 y la fila «12 - 13 MINI»). Con autorización, cargar los 292 precios en el UAT siguiendo el procedimiento de la herramienta: instantánea y normalización el mismo día, vista previa en la aplicación, respaldo y aplicación. La pestaña «Precios» se analiza aparte (P-37).

## P-40. Interfaz de la conciliación de inventario (08/12/2026)

Hallazgos del PO en la validación funcional en el UAT (DEC-AJ-74):

| N.º | Hallazgo | Propuesta |
|---|---|---|
| P-40.1 | Demasiados indicadores con la misma jerarquía visual | Separar los operativos (qué se ajusta, qué queda sin ajustar, qué impide aplicar) de los analíticos (exactitud, cobertura, diferencia neta) |
| P-40.2 | Terminología demasiado técnica | Textos en lenguaje de la operación |
| P-40.3 | Información repetida | Cada dato una sola vez; el resto, en detalles desplegables |
| P-40.4 | Una tarjeta extensa por cada excepción | Agrupar por motivo, con los productos afectados en tablas compactas |
| P-40.5 | Demasiadas columnas visibles en la tabla de productos (12) | Pocas columnas, y el resto en el detalle desplegable de la fila |
| P-40.6 | Conteos distintos, 273 y 274, para las excepciones | Un solo conteo, en productos o SKU, con los motivos aparte |

**Causa de P-40.6.** Las dos cifras cuentan cosas distintas: la tarjeta «Sin ajustar» cuenta productos y SKU (239 + 34 = 273), y el panel «Quedan sin ajustar», motivos. `paños` pasó a tener dos con el ajuste de prueba (alta posterior y ajuste manual posterior): 274. Reproducido con el motor y los datos del UAT en solo lectura. No afecta al cálculo.

**Implementado (08/12/2026), solo presentación:** resumen de cuatro tarjetas, indicadores en un desplegable, excepciones agrupadas por motivo, tabla Simple o Detallada y un solo conteo de pendientes, por producto o SKU. Sin cambios en el motor, las fórmulas ni la API. «Ausentes del PDF» ya no incluye los SKU repetidos. `CONC-0000` no muestra las cuatro tarjetas, porque no ajustó nada.

**Mejora menor pendiente:** el impedimento «Fecha anterior a la última conciliación» muestra las fechas en formato técnico (`2026-11-29T10:00:00-03:00`). El texto es del backend.

**Decidido al registrarlo:** no se rediseñaba todavía. Se evaluaba con la vista previa de un PDF nuevo: la de los hallazgos tenía casi todo en excepción porque faltaba `CONC-0000` (registrada el mismo día; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 25.8) y no era representativa. El rediseño no cambia el motor ni los saldos.

## P-41. Ajustes del UAT, entrega 1

**Decidido por el PO (08/12/2026), implementado y aprobado (09/12/2026)** (DEC-AJ-75 a 79):

- **REQ001, anular la Orden.** Una acción con motivo y quién la pidió (cliente o interna). Reemplaza las condiciones previas de DC31: solo la impiden el trabajo en ejecución o terminado. Con el equipo en el local, la custodia sin definir o dinero a favor, la Orden queda CANCELADA y abierta, fuera del Taller y a la vista de Recepción, y se cierra al completarlo. Las anulaciones figuran en el reporte operativo.
- **REQ003.** Recepción no ve la sección Historial de la Orden (es de presentación: la API no cambia). Reemplaza en esto a DEC-AJ-01.
- **REQ005.** Nombre, teléfono y email del cliente se editan desde una Orden en cualquier estado (no el DNI). Cambia el registro; la copia de una Orden cerrada y los documentos emitidos no. Otras Órdenes abiertas del cliente conservan su copia. Reutilizar un cliente no borra su email.
- **REQ010.** Compras muestra el stock actual de cada solicitud y acumula las cantidades del mismo insumo. No guarda el stock al momento de solicitar.
- **REQ011.** Recepción, Coordinación y Administración modifican el precio de un trabajo hasta la entrega, con motivo. La aceptación del cliente se registra aparte.

Migración `20261209000100` (aditiva): se aplica antes de publicar el backend.

**Precisiones de la aprobación (09/12/2026):**

- **Anulaciones:** sin el dato de quién la pidió, la anulación queda **sin clasificar** y no se asume interna. La API acepta que falte durante el despliegue; la pantalla lo exige.
- **Compras:** también se acumula sobre una línea cargada a mano. Tildar, destildar o volver a tildar no duplica cantidades. La cantidad final sigue editable.
- **Precio:**
  - la aceptación del precio anterior no vale para el nuevo;
  - Recepción registra la aceptación después;
  - los pagos no cambian y el saldo se recalcula;
  - el dinero a favor se devuelve por el circuito de siempre.

**Casos residuales de QA, que se mantienen documentados:**

- **B2:** una Orden anterior al registro de recepción, si se anula, queda sin una tarea visible. Antes de publicar se busca con el bloque 1 de [`precheck_entrega1.sql`](../supabase/scripts/validacion_uat/precheck_entrega1.sql), en solo lectura.
- **B4:** en el modo de demostración (JSON), editar el cliente de una Orden cerrada da un error genérico. No afecta PostgreSQL.
- **Vuelta atrás:** con el código anterior, las anuladas con devolución pendiente no aparecen en las bandejas (sección 26.5).

**Falta:** la aprobación funcional del PO en el UAT. La integración (PR #2) y la publicación se hicieron el 09/12/2026. La entrega 2 (REQ002, 004, 006 y 007) no está autorizada; REQ008 y REQ009 esperan información.

### Entrega 1.1 (ajustes de la validación funcional en el UAT)

**Pedida por el PO, implementada y aprobada (09/12/2026)** (DEC-AJ-80 a 82), rama `feat/uat-ajustes-e1-1`:

- **REQ001.1, anular en un paso.** El formulario se abre con «El cliente» y el motivo nuevo «Cliente confirma y luego cancela» (`CANC-CLIENTE`, primero del catálogo) ya elegidos. Las observaciones son opcionales y no hay casilla de confirmación: se abre el diálogo y se aprieta «Anular la Orden». Sin observaciones, el historial y el reporte registran el nombre del motivo. Los demás motivos siguen y «Otro» sigue pidiendo descripción.
- **REQ005.1, «Editar datos del equipo».** En Cliente y equipo: marca, modelo, variante, color, IMEI y número de serie, hasta la entrega, también con la recepción confirmada. Motivo obligatorio y permiso de corregir el ingreso. La versión guarda cada dato anterior y nuevo, el usuario y la fecha. El IMEI no va al historial, y un IMEI de otro equipo pide confirmación. Si cambia el modelo, el formulario lo avisa antes de guardar y el historial lo registra:
  - se vuelve a calcular el precio de lo que espera la autorización del cliente, y lo autorizado conserva el suyo con la marca «Precio de otro modelo»;
  - las piezas elegidas que no sirven se anulan o se reemplazan por la única compatible;
  - las reservadas o consumidas no cambian (ni la reserva ni el stock), se marcan «No compatible con el modelo actual» y se sustituyen a mano.

  Los comprobantes emitidos, los pagos y las garantías no cambian. ABI-41 queda resuelto para los datos del equipo; para la falla reportada y los demás datos de la recepción sigue abierto.
- **REQ010.1, «Ver solicitud».** En la orden de compra nueva, cada solicitud despliega producto, SKU, cantidad, quién la pidió, fecha, origen, motivo, Órdenes, stock (físico, reservado, disponible y en camino) y estado, sin cambiar la selección ni las cantidades.

Migración `20261209000200` (aditiva e idempotente, solo agrega `CANC-CLIENTE`): se aplica antes de publicar el backend.

**Pendientes que se mantienen:**

- Mostrar el nombre de quien pidió la solicitud en lugar de su código: mejora visual pendiente.
- El cargador de datos de validación local no funciona desde DEC-AJ-45 ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-25). No se corrige en esta iteración.

**Falta:** la aprobación funcional del PO en el UAT. La integración (PR #3) y la publicación se hicieron el 09/12/2026 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 27.6).

## P-42. Ajustes del UAT, entrega 2

**Aprobado por el PO el 10/12/2026** (DEC-AJ-83 a 86 y las modificaciones de decisiones y reglas existentes; DEC-AJ-85 modificada el mismo día). Integrado en `mvp-v2` (`be714f5`) y publicado en el UAT el 10/12/2026 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 28.7). **Pendiente la aprobación funcional del PO** (recorrido en 28.8):

- **REQ007 (D5), «Nueva Orden» en una pantalla.** Cliente, equipo, PIN, una o más reparaciones (precio y garantía de la configuración, editables con motivo), check-in, observaciones, seña y resumen económico. Crea la Orden e imprime la Orden de Recepción en un paso. Sin reparaciones, la Orden queda para el diagnóstico técnico. Una reparación sin precio para el modelo solo la carga Coordinación o Administración (`PRECIO_MANUAL`): Recepción la quita para crear la Orden.
- **REQ004 (D7), Orden de Recepción.** Documento principal, con firmas del cliente y del local, sin PIN ni tiempo estimado. Nuevas versiones sin pisar las anteriores. El comprobante de autorización ya no se emite; los emitidos se conservan y no figuran en Documentos.
- **REQ002 (D8), PIN de desbloqueo.** Opcional y cifrado. Lo cargan, modifican, eliminan y ven Recepción, Técnico, Coordinación y Administración (DEC-AJ-85 modificada por el PO el 10/12/2026; antes Administración solo lo veía). Se borra al entregar, al devolver y con «Equipo no recibido»; se conserva si la Orden se anula con el equipo en el local.
- **REQ006 (D9), repuestos fuera de la configuración.** Primero los configurados y después todo el catálogo. Un repuesto incompatible pide advertencia y motivo. Lo agregan Técnico, Coordinación y Administración, también con el trabajo iniciado. Usa la reserva, la liberación y el consumo existentes; un agregado que deja de ser Repuesto se quita antes de iniciar.
- **D6 (garantía y tiempo estimado).** Solo análisis: no hay campo de tiempo estimado; hace falta una decisión del PO antes de implementar.

Migración `20261210000100` (aditiva). Requisito de publicación: el secreto `RMA_PIN_CLAVE` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 28).

**Riesgos residuales aceptados:**

- **El PIN en el almacenamiento JSON** (hallazgo 7 de la revisión independiente, sin corregir): guardar, borrar o retirar el PIN se escribe antes que la Orden, sin transacción común. Si falla la escritura de la Orden, el PIN puede quedar cambiado o borrado. Afecta solo al modo JSON (demo y pruebas); el UAT y producción usan PostgreSQL, donde todo va en una transacción.
- **La clave `RMA_PIN_CLAVE` es obligatoria** para el PIN en el UAT y en producción. Perderla o rotarla deja ilegibles los PIN guardados (se vuelven a cargar); no hay recifrado ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 28.5).
- **Los respaldos conservan el PIN cifrado** hasta su borrado (35 días, más el borrado suave del bucket). Una versión de la clave no se destruye mientras quede un respaldo cifrado con ella.
- **Vuelta atrás a la versión anterior:** no borra el PIN al entregar, devolver o marcar «no recibido». La versión nueva lo oculta y `supabase/scripts/validacion_uat/pin_tras_vuelta_atras.sql` lo borra al volver (sección 28.3).
- **Precio manual:** Recepción no puede crear una Orden con una reparación sin precio para el modelo; la quita, o la carga Coordinación o Administración.
- **Comprobantes de autorización históricos:** se conservan en la base y en el historial, pero no figuran en Documentos.
- **El cargador de datos de la validación local** no funciona desde DEC-AJ-45 ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-25); es anterior a esta entrega y no se corrige aquí.

## P-43. REQ012: el Técnico crea y define las Órdenes de Equipos RT

**Aprobado por el PO el 10/12/2026** (DEC-AJ-87, `rt-rma-app` `spec/uat-req012` `44aa3ba`). El 11/12/2026 aprobó la implementación: Coordinación RMA conserva sus permisos, se acepta la vuelta atrás documentada, el Técnico define sin pedir revisión técnica, y se aprueban la bandeja nueva y la estrategia de migración. El mismo día amplió REQ012 con el ingreso automático a la cola, para que el Técnico complete el circuito sin Recepción ni Coordinación. Rama `feat/uat-req012-rt-tecnico`, integrada en `mvp-v2` (`e7a399c`, PR #7).

**Estado: PUBLICADO EN UAT el 12/12/2026 — PENDIENTE DE APROBACIÓN FUNCIONAL DEL PO.** Backend `rt-rma-uat-api-00071-wow` y frontend `dpl_GsgCjdwTxgP2f5xAB1CfadF77jaw`. Resultado del despliegue y recorrido para la validación: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 29.6 y 29.7.

- **Permisos.**
  - Nuevo permiso configurable `ORDEN_RT_CREAR`, «Crear Órdenes de Equipos RT». Por defecto lo tienen Recepción y Técnico. Lo exige el servicio al crear una Orden `RT_INTERNO`, desde un producto de Equipos RT o sin él.
  - `ORDEN_CREAR` pasa a ser «Crear Órdenes de clientes externos» y conserva sus roles. El Técnico no crea Órdenes de clientes, tampoco por la API directa.
  - El identificador provisional, para un equipo sin IMEI, acepta `ORDEN_CREAR` o `ORDEN_RT_CREAR`.
  - `PRODUCTOS_RT_CONSULTAR` suma al Técnico. La sincronización sigue siendo solo de Administración.
- **Definición.** En una Orden `RT_INTERNO` en el ingreso (`REQUERIMIENTO`), cargar los trabajos y finalizar la definición también lo puede hacer quien tiene `DETALLE_DEFINIR_TECNICO`. En las Órdenes de clientes externos esto no cambia: el Técnico no define en el ingreso.
- **Bandeja.**
  - El Técnico tiene «Definir trabajos de Equipos RT» (`DEFINICION_RT`), que muestra solo Órdenes RT en el ingreso (`REQUERIMIENTO`) con acciones de definición. Las que están en revisión técnica siguen en «Revisiones técnicas».
  - Si el usuario también es Recepción, la bandeja no se muestra, porque esas Órdenes ya aparecen en «Definición».
  - La vista de taller no cambia.
- **Ingreso automático a la cola** (ampliación del 11/12/2026).
  - Una Orden `RT_INTERNO` entra sola a la cola con prioridad 4 - Normal en el mismo comando que la habilita (PROC-REP-140), sin comprobante de ingreso y con cualquier rol. Reutiliza `encolar_si_ingreso_automatico` de Cliente Externo (`application/cola.py`).
  - Valen la factibilidad, la factibilidad parcial, los recursos, las reservas y la habilitación de siempre. Sin ningún trabajo factible, la Orden espera y entra sola cuando se habilita con la revalidación o el override.
  - La prioridad se asigna una sola vez: no se duplica el ingreso ni se pisa una prioridad asignada. La cambian después los roles de `PRIORIDAD_CAMBIAR` (el Técnico incluido).
  - El Técnico **no** recibe `PRIORIDAD_DEFINIR`.
  - Las Órdenes RT que al desplegar ya estaban habilitadas sin prioridad no entran solas: siguen en «Priorizar e ingresar a la cola» de Recepción y Coordinación.
  - Cliente Externo y Garantía RMA no cambian. ABI-21 queda solo para la Garantía RMA.
  - Después de la ejecución, el control de la reparación sigue siendo de `CONTROL_TECNICO` (Recepción por defecto, configurable); REQ012 no lo cambia.
- **Mensajes.** La situación «Pendiente de definición» de una Orden RT muestra como responsable a «Recepción o Técnico», según los roles configurados. El texto «Recepción los agrega» solo aparece en el ingreso de clientes externos.
- **Frontend.**
  - «+ Crear Orden de Reparación» en Equipos RT usa `ORDEN_RT_CREAR` (`creaOrdenesRt`).
  - El menú Equipos RT incluye al Técnico en el predeterminado.
  - «+ Nueva orden» del listado sigue con `ORDEN_CREAR`.
- **Migración `20261211000100_req012_orden_rt_crear`.** Solo datos de `rma.permiso`; no cambia tablas.
  - Si `ORDEN_CREAR` estaba configurado, copia esos roles a `ORDEN_RT_CREAR` y suma al Técnico. En el UAT, «Coordinación RMA y Recepción» pasa a ser «Coordinación RMA, Recepción y Técnico».
  - Si `PRODUCTOS_RT_CONSULTAR` estaba configurado, le suma el Técnico.
  - Cada cambio queda auditado con el usuario del último cambio de ese permiso.
  - Sin configuración previa, no agrega filas: rige el predeterminado, también en una inicialización nueva.
  - Es idempotente y no pisa una fila existente de `ORDEN_RT_CREAR`.
  - No toca la fila de `ORDEN_CREAR`.
- **Pruebas.**
  - `tests/test_req012_rt_tecnico.py`: separación, definición, bandeja, situación, configuración, usuarios con uno o varios roles, e ingreso automático a la cola (recorrido completo con un usuario solo Técnico, creada por Recepción, prioridad no repetida y modificable, factibilidad parcial, espera de recursos con revalidación, Órdenes ya habilitadas y Cliente Externo sin cambios).
  - `tests/test_api_exc_rep_001.py`: la Orden RT que espera recursos entra a la cola al revalidarlos (expectativa actualizada).
  - `tests/postgres/test_req012_migracion_postgres.py`: la migración.
  - `test_equipos_rt_postgres.py` y `test_productos_rt_postgres.py`: expectativas actualizadas.
  - `app/frontend/tests/req012-equipos-rt.test.ts`.

**Riesgos residuales:**

- **Vuelta atrás a la versión anterior.** El backend anterior ignora `ORDEN_RT_CREAR` y vuelve a usar `ORDEN_CREAR` para las dos clases de Órdenes. El Técnico deja de crear Órdenes RT y de consultar productos con el predeterminado anterior, salvo que la migración le haya sumado `PRODUCTOS_RT_CONSULTAR` configurado. Las Órdenes creadas se conservan.
- **Coordinación RMA en el UAT.** Por la configuración vigente de `ORDEN_CREAR`, conserva el alta de Equipos RT. Si no corresponde, se quita desde Roles y permisos.
- **Modo JSON (demo y pruebas).** No hay `rma.permiso`, así que rigen los predeterminados del código.
- **El Técnico no puede «Solicitar revisión técnica»** de una Orden RT en el ingreso, porque es una acción de Recepción. Define los trabajos directamente.
- **Órdenes RT ya habilitadas sin prioridad** al desplegar: no entran solas a la cola. Las prioriza Recepción o Coordinación, como hasta ahora.
- **Vuelta atrás con el ingreso automático:** las Órdenes RT que entraron solas a la cola quedan en cola con prioridad 4; con la versión anterior las nuevas vuelven a esperar la priorización manual.

## P-44. REQ021: el Técnico actualiza Equipos RT desde Gestión RT

**Estado: CONFIGURADO EN UAT — PENDIENTE DE VALIDACIÓN FUNCIONAL DEL PO.** El operador incorporó al Técnico a `PRODUCTOS_RT_SINCRONIZAR` desde Configuración en el UAT el 12/12/2026. Aprobado por el PO el 12/12/2026 (DEC-RT-05 ampliada, `rt-rma-app` `spec/uat-req021` `a0f8d17`). Sin cambios de código ni de los predeterminados; sin despliegue ni migración. El único cambio remoto es la configuración del permiso, hecha por el operador desde la aplicación.

- **Permiso:** `PRODUCTOS_RT_SINCRONIZAR` («Sincronizar los Productos de Gestión RT en reparación») controla el botón «Actualizar» de Equipos RT (`POST /api/rt-products/sync`) y el historial de intentos (`GET /api/rt-products/syncs`). Es configurable, no requiere otro permiso y ninguna otra función lo usa. Predeterminado: solo Administración. En el UAT, al 12/12/2026: Administración, Coordinación RMA y Recepción.
- **Cómo se resuelve:** Administración marca Técnico en ese permiso desde Configuración → Roles y permisos (con auditoría). No hay roles fijos en el backend ni en el frontend; el Técnico ya llega a la pantalla con `PRODUCTOS_RT_CONSULTAR` (REQ012).
- **Reglas que se conservan:** solo lectura de Gestión RT (credencial `spreadsheets.readonly`, DEC-RT-01), sin permisos sobre el inventario de Ventas; una lectura no confiable se rechaza sin cambiar la copia; cada intento registra usuario, fecha, resultado y contadores; una reserva por copia (`sincronizacion_origen_en_curso`, 10 minutos) impide dos sincronizaciones a la vez.
- **Efecto lateral:** las equivalencias de modelos que se proponen solas después de sincronizar (DEC-AJ-36) quedan a nombre de quien sincronizó; aprobarlas sigue exigiendo editar modelos de equipo.
- **Falta:** que el PO valide que el Técnico ve «Actualizar» en Equipos RT y que el intento queda registrado a su nombre. La consolidación del registro maestro de requerimientos (REQ001 a REQ021, con sus subrequerimientos) queda para el próximo discovery.

## P-45. Entrega 1 de Recepción: Nueva Orden más simple, PIN visible y WhatsApp

**Aprobado por el PO el 12/12/2026** (discovery de Recepción, [`recepcion-discovery.md`](recepcion-discovery.md), D-8 a D-11) y su implementación el 13/12/2026, con las decisiones finales sobre el PIN y el texto de Documentos. Decisiones: DEC-AJ-88 y DEC-AJ-85 (3) modificada, en `rt-rma-app` `spec/uat-recepcion-e1e2` `b5fe0f7`, publicada. Commit `7a2dc24`, integrado en `mvp-v2` (`d8d39fb..d0073d0`, PR #8).

**Estado: PUBLICADO EN UAT el 14/12/2026 — PENDIENTE DE APROBACIÓN FUNCIONAL DEL PO.** Solo frontend; sin migración ni cambios de API. Frontend `dpl_4nfuUWXTbimkouKaiocmrwwkju9C`, junto con P-46. Resultado, vuelta atrás y recorrido de validación: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 30.6 y 30.7.

- **REQ007.1 y 007.2.** Cliente: nombre y apellido, DNI y teléfono. Equipo: IMEI (con el identificador provisional y la búsqueda de identidad), marca, modelo y variante, color y PIN. Las validaciones no cambian.
- **REQ007.4 (D-8).** Nueva Orden no carga seña; el resumen muestra el «Total estimado». El alta ya no envía `sena`; el backend la sigue aceptando por compatibilidad. Pagos, cobros, anticipos y devoluciones posteriores no cambian. La descripción de la Orden de Recepción en Documentos ya no menciona la seña del alta (muestra lo pagado y el saldo si hay pagos registrados); los documentos emitidos no cambian.
- **REQ002.1 (D-9).**
  - Dentro de la Orden, quien tiene `PIN_DESBLOQUEO_VER` ve el PIN sin apretar «Ver». Se pide (`GET /unlock-pin/value`, sin caché) solo con «Cliente y equipo» abierta. Al cerrar la sección o cambiar de Orden se borra de la pantalla, verificado en el navegador.
  - En el alta y en «Modificar» el PIN se escribe a la vista, con atributos que piden al navegador y a los gestores de contraseñas no autocompletarlo ni guardarlo (`ATRIBUTOS_CAMPO_PIN`). Que los respeten depende de cada navegador.
  - Cifrado, permisos, eliminación automática y exclusión de documentos, reportes, logs e historial: sin cambios.
- **REQ016 (D-10 y D-11).** Al crear la Orden se abre la Orden de Recepción con Imprimir, Descargar y «Enviar WhatsApp». El mensaje es el aprobado, con el nombre y el teléfono vigentes del cliente y «Rosario Tecno» fijo. No registra el envío ni usa servicios de mensajería. Con un teléfono inválido avisa; si el navegador no abre WhatsApp, ofrece el enlace. Se corrige el error al compartir una Orden de Recepción sin reparaciones.
- **Pruebas:** `app/frontend/tests/recepcion-entrega1.test.ts` y `uat-entrega2-alta.test.ts` (expectativas de la seña actualizadas por D-8).

**Riesgos residuales:**

- **Autocompletado del PIN:** los atributos son un pedido al navegador; algunos navegadores o extensiones pueden ignorarlos.
- **Ventanas emergentes:** «Enviar WhatsApp» abre otra pestaña; un bloqueador puede impedirlo. Para eso queda el enlace visible (como P2-14).
- **Pruebas de componentes:** las pruebas de React revisan el código fuente, no la pantalla dibujada; se complementaron con un recorrido en el navegador con datos ficticios locales.

## P-46. Entrega 2 de Recepción: buscador de clientes y equipos

**Aprobado por el PO el 12/12/2026** (D-1 y D-2) y su implementación el 13/12/2026, con las decisiones finales: botones separados, aviso de Orden abierta por equipo de cualquier cliente y equipos sin IMEI ni serie. Decisión DEC-AJ-89 en `rt-rma-app` `spec/uat-recepcion-e1e2` `b5fe0f7`. Commit `cae7349`, sobre P-45, integrado en `mvp-v2` (`d0073d0`, PR #8).

**Estado: PUBLICADO EN UAT el 14/12/2026 — PENDIENTE DE APROBACIÓN FUNCIONAL DEL PO.** Backend `rt-rma-uat-api-00074-pol` y frontend `dpl_4nfuUWXTbimkouKaiocmrwwkju9C`; sin migración ni índices. Permisos verificados en el UAT con las cuatro cuentas, solo lectura. Resultado, vuelta atrás y recorrido: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 30.6 y 30.7.

- **Dos botones en Nueva Orden.** «Consultar datos por DNI» (antes «Buscar datos», DEC-AJ-28) consulta la fuente externa autorizada y conserva sus funciones y validaciones. «Buscar cliente o equipo» consulta el historial interno de RMA en una ventana. Los dos exigen `CLIENTE_BUSCAR`.
- **Endpoint** `GET /api/clients/search?q=&usuario_id=`, de solo lectura.
  - Criterios: DNI de 7 u 8 dígitos (exacto), IMEI de 14 a 16 dígitos (o el identificador provisional) y texto de 3 o más letras (cada palabra contenida, sin mayúsculas ni acentos).
  - Tope de 20, el más reciente primero, con aviso si hay más. `q` de hasta 100 caracteres y 6 palabras.
  - Devuelve los datos actuales del cliente y sus equipos distintos. No devuelve PIN, observaciones, trabajos, precios, pagos, garantías ni documentos.
- **Acciones.** «Cargar solo el cliente» (nombre, DNI y teléfono, y lo vincula; quita el equipo que hubiera cargado otra búsqueda) y «Cargar cliente y equipo». Todo queda editable; un dato escrito a mano que difiere pide confirmación (VAL-19).
  - El equipo se vincula por IMEI o número de serie.
  - Un equipo sin ninguno de los dos se carga sin vincular su historial, con un aviso.
- **Aviso de Orden abierta (D-2 ampliado).** Abarca el mismo equipo (ID, IMEI o número de serie) de cualquier cliente. Es solo informativo: sin bloqueos.
  - De otro cliente no se informa ningún dato.
  - Su número de Orden solo se muestra a quien tiene `ORDENES_CONSULTAR`; al resto se le avisa sin el número.
  - Se conservan las reglas de duplicidad y la búsqueda del DNI previa a «Crear Orden».
- **Rendimiento,** medido en PostgreSQL local con datos sintéticos.
  - Con 10.000 Órdenes y 6.000 clientes (operación estimada), la respuesta completa tarda 48–74 ms de mediana y 56–110 ms de p95.
  - Con 100.000 Órdenes, entre 0,3 y 0,8 s.
  - No se agregan índices. Criterio para incorporarlos: [`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-37.
- **Pruebas:**
  - `app/backend/tests/test_busqueda_clientes.py` (40: criterios, permisos, datos excluidos, Orden abierta propia y de otro cliente, número oculto sin `ORDENES_CONSULTAR`, topes);
  - `tests/postgres/test_busqueda_clientes_postgres.py` (9);
  - `test_matriz_permisos.py` y `test_e3_sql_y_ajustes.py`, que incorporan la ruta y el módulo nuevos;
  - `app/frontend/tests/recepcion-entrega2.test.ts`.

**Riesgos residuales:**

- **Diferencias entre JSON y PostgreSQL.** En JSON (demo) no hay clientes sin Órdenes y los datos del cliente salen de su Orden más reciente. En PostgreSQL el nombre se busca en el registro actual.
- **Acentos.** Se normalizan los del español (á, é, í, ó, ú, ü, ñ); otras letras con diacríticos, como ç o ã, no.
- **Modelo.** Si el nombre histórico del equipo no coincide con el catálogo técnico, el modelo queda cargado a mano.
- **Escala.** Ver P2-37.

## P-47. Entrega 3 de Recepción: autonomía para corregir y trazabilidad del inventario

**Pedido del PO el 14/12/2026** (iteración Entregas 3, 4 y 5); **alcance aprobado el 15/12/2026, con precisiones**. Decisiones DEC-AJ-90 (REQ017), DEC-AJ-91 (REQ007.5) y DEC-AJ-92 (REQ020) en `rt-rma-app` `spec/recepcion-e3` `e71ed6f` (evidencia en `e98d166`), commiteadas en local. Seguimiento: [`registro-maestro-requerimientos.md`](registro-maestro-requerimientos.md). Despliegue preparado: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 31.

**Estado: PUBLICADA EN UAT — PENDIENTE DE VALIDACIÓN FUNCIONAL PO.** Integrada en `mvp-v2` (PR #9, `3beca62`) y publicada en el UAT el 17/12/2026, junto con las Entregas 4 y 5 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 34.7).

- **REQ017 (2.1), por permisos existentes.** Recepción ya corrige por defecto el cliente (nombre, teléfono y email), los datos del equipo, el PIN, los precios y los trabajos adicionales. Los repuestos requieren `PIEZA_ELEGIR`: el PO lo habilita en Configuración › Sistema › Permisos. No hubo desarrollo.
- **REQ017 (2.2, F1).** «Corregir falla y observaciones del ingreso», en Cliente y equipo, con la recepción confirmada y hasta la entrega.
  - `PUT /api/orders/{id}/reception/correction`, permiso `INGRESO_CORREGIR`, motivo obligatorio.
  - Reutiliza la auditoría de las correcciones del ingreso (DEC-MI-07): una versión con cada dato anterior y nuevo, quién y cuándo, y el paso en el historial (ACC-REP-023).
  - Con el texto único (DEC-UX-03) la falla y las observaciones se corrigen juntas.
  - No cambian los accesorios (ABI-41 sigue abierto solo para ellos), las notas internas, el check-in, la custodia ni los documentos emitidos.
- **REQ017 (F9).** Recepción ve las correcciones del ingreso en Cliente y equipo, sin abrir el Historial (REQ003).
- **REQ017 (2.3, F5).** Si la Orden de Recepción vigente muestra un dato modificado después de emitirla (cliente, equipo, falla, estado físico u observaciones), Cliente y equipo y Documentos lo avisan.
  - Se emite una versión nueva con el mecanismo existente, a pedido: no es obligatoria. La anterior y su firma no cambian.
  - Sin trabajos autorizados vigentes (por ejemplo, Orden cancelada) se avisa sin ofrecer la versión nueva.
  - **PO, 15/12:** registrar el IMEI real de un equipo cuya Orden de Recepción dice «IMEI no disponible» **sí** la deja desactualizada: se avisa, sin modificar el documento ni obligar a reemitir.
  - **PO, 15/12:** el aviso exige evidencia registrada de la modificación posterior a la emisión (la versión de la recepción que la reemplazó, con su fecha, o el paso «datos del cliente modificados»). Un dato que el documento no tenía, en una Orden anterior, no se toma como modificación: no se deduce historia que no existe.
- **REQ007.5.** Nueva Orden abre con «Cliente externo»; se puede cambiar. Solo frontend. No toca el alta desde Equipos RT ni desde Garantía RMA.
- **REQ020.** Inventario › «Movimientos y cambios».
  - **Movimientos de stock:** el libro existente, con filtros por período, producto, usuario y tipo, orden y enlace a la Orden. El stock anterior y posterior que no se registró se muestra como «No registrado». Las reservas y los consumos de las Órdenes los registra el sistema sin usuario («Sistema (proceso)»): el filtro por usuario alcanza a los ingresos y ajustes.
  - **PO, 15/12:** los días de los filtros se interpretan en America/Argentina/Cordoba, cualquiera sea la zona del navegador.
  - **Cambios del catálogo:** la auditoría existente de Productos, Categorías y Marcas, separada del stock (`GET /api/inventory/catalog-changes`). Cada entidad se ve con su permiso de consulta.
  - **PO, 15/12, precios:** cada dato económico se ve con el permiso de consulta existente de su tipo de precio, sin ampliar ninguno. El precio de venta del Producto («Precio de venta») se ve con `INSUMO_CONSULTAR`, el mismo permiso con el que ya se ve en el listado de Productos. Los costos de compra no pasan por esta auditoría ni por los movimientos: se consultan en Compras (`COMPRAS_CONSULTAR`).
  - Sin PostgreSQL (demo) no hay auditoría.
- **REQ018 y REQ019.** Por configuración. REQ018 está vigente en el UAT (`STOCK_GESTIONAR` y `DEVOLUCION_STOCK` con Recepción). Para REQ019, el PO habilita `CATEGORIA_INSUMO_CREAR` para Recepción en Configuración › Sistema › Permisos.
- **Migración `20261215000100_req017_correccion_ingreso.sql`.**
  - Reemplaza `rma.recepcion_decidida_no_cambia()`: una recepción confirmada solo cambia `estado_fisico` y `observaciones`.
  - Sin cambios de tablas. Idempotente.
  - El backend anterior sigue funcionando con la migración aplicada, así que la vuelta atrás no exige revertirla.
  - Además, el adaptador de PostgreSQL acepta ese cambio solo con la versión anterior auditada (con motivo) en la misma escritura. La suite completa de `tests/postgres` lo detectó con `test_a4_una_recepcion_decidida_no_se_corrige`, que no se modificó.
- **Pruebas:**
  - `tests/test_recepcion_e3_correcciones.py` y `tests/test_recepcion_e3_inventario.py`;
  - `tests/postgres/test_recepcion_e3_correcciones_postgres.py` (trigger y adaptador), `test_recepcion_e3_inventario_postgres.py` y `test_recepcion_e3_permisos_postgres.py` (sesión real: qué ve cada rol y el precio de venta);
  - `test_matriz_permisos.py`;
  - frontend: `tests/recepcion-e3-req017.test.ts`, `recepcion-e3-req0075.test.ts` y `recepcion-e3-req020.test.ts`.
  - `tests/test_e2_equivalencia.py` (Q10): los movimientos con período dan lo mismo que filtrando todas las Órdenes.
- **Resultados sobre la versión definitiva (15/12/2026):** backend 2886 pasan y 919 se omiten; `tests/postgres` completa (con la migración `20261215000100`), 923 pasan; frontend 651 de 651 y TypeScript sin errores; `ruff` sin observaciones. Commits locales: `2ca80ad` (REQ020), `26108c4` (REQ007.5) y `fbc2e29` (REQ017).
- **Rendimiento de la vista global de movimientos (medición local, 15/12/2026).** Punta a punta (`GET /api/inventory/movements`, 15 repeticiones después de una de calentamiento), PostgreSQL local descartable con datos ficticios. Script: `app/backend/tests/postgres/medicion_movimientos_inventario.py` (fuera de la suite). Genera 20 Órdenes reales por la API (alta, ingreso, toma y ejecución con consumo) y las replica con el repositorio, con los movimientos repartidos en el último año. La primera medición mostró que la consulta cargaba todas las Órdenes con movimientos y filtraba en memoria: con 3.600 Órdenes (un año a 300 por mes, la hipótesis de P2-37), 7,7 s de mediana para los últimos 30 días. **Corregido sin índices ni migraciones:** el filtro de la base que elige las Órdenes (`ordenes.filtro_movimientos`) aplica también el período, y solo se cargan las que tienen algún movimiento en él (completas; el resultado es el mismo). Mediana / p95 en ms, después de la corrección:

  | Consulta | 100 Órdenes | 1.000 Órdenes | 3.600 Órdenes |
  |---|---|---|---|
  | Últimos 30 días (predeterminado) | 75 / 216 | 202 / 337 | 770 / 842 |
  | Un tipo y 7 días | 88 / 133 | 92 / 197 | 132 / 354 |
  | Sin período (rango personalizado abierto) | 144 / 263 | 2.407 / 2.631 | 8.533 / 8.834 |
  | Un producto, sin período | 158 / 277 | 2.340 / 2.480 | 8.586 / 8.929 |

  La vista siempre consulta con período (7, 30 o 90 días, o el rango elegido). Las consultas sin período siguen creciendo con la cantidad de Órdenes: queda registrado en [`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-38. Un índice no cambia el resultado: el tiempo está en reconstruir las Órdenes, no en buscar los movimientos.
- **Validación visual local** (15/12/2026, PostgreSQL local descartable, datos ficticios): aviso por corrección y por el IMEI real, formulario, Documentos, Nueva Orden, movimientos y la auditoría con altas y modificaciones de Productos y Categorías y el «Precio de venta». Capturas fuera del repositorio: `C:\Users\isma_\repositorios-rt\capturas-revision-po\entrega3\`.

**Riesgos residuales:**

- **Rendimiento.** Con 3.600 Órdenes, los últimos 30 días tardan 0,8 s; un rango abierto o sin período, unos 8,5 s (P2-38). La auditoría del catálogo lee completas las tres entidades.
- **Órdenes históricas.** Con la regla de evidencia, una Orden anterior cuyo documento se desactualizó por una vía que no deja versión ni paso del historial no avisa. Se prefirió no inventar historia (decisión del PO).
- **Valores técnicos en la auditoría.** Algunos valores se muestran como se guardan (`true`, `SIN_LOTE`, códigos `CAT-…`), como en la auditoría de Configuración.
## P-48. Entrega 4: garantía única por Orden y check-in OK / NO OK (REQ015 y REQ007.3)

**Aprobado por el PO el 15/12/2026** (decisiones D-G1 a D-G22 de [`garantias-propuesta-entrega4.md`](garantias-propuesta-entrega4.md)). Decisiones DEC-AJ-93 y DEC-AJ-94 en `rt-rma-app` `spec/garantias-e4` `d7c89c4`. Rama `feat/garantias-e4`, commiteada en local sobre la Entrega 3 (orden E3 → E4 → E5).

**Estado: PUBLICADA EN UAT — PENDIENTE DE VALIDACIÓN FUNCIONAL PO.** Integrada en `mvp-v2` (PR #10, `d7f7d5d`) y publicada en el UAT el 17/12/2026, con los Términos v3 y `GARANTIA_AJUSTAR` para Administración ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 34.7). Cierre técnico aprobado por el PO el 16/12/2026, con las decisiones de garantías de ese día. Migración `20261216000100` (aditiva). Despliegue, compatibilidad y vuelta atrás: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 32.

- **Garantía de la Orden.** Una sola garantía por Orden, que cubre sus trabajos y repuestos y corre desde la entrega. Cada trabajo guarda una copia sincronizada (la Orden manda). Agregar o cancelar trabajos no la cambia.
- **Parámetros generales** en Configuración › Garantía de las Órdenes: check-in OK 90 días y NO OK 30 días (las dos causas comparten el plazo). Cada Orden guarda los vigentes al crearse. La garantía por Tipo, variante o modelo ya no se muestra ni se aplica a las Órdenes nuevas; los valores se conservan.
- **Alta sin check-in:** «Garantía a definir según check-in». El alta ofrece «Check-in OK», «Check-in NO OK» (con la causa obligatoria) o «Registrar después», y una garantía distinta con motivo.
- **Check-in** con dos botones; NO OK exige «Presenta fallas» o «No se pudo comprobar el funcionamiento». Se corrige hasta la entrega con motivo, también al cambiar solo la causa. Los registros anteriores conservan su texto («Realizado» / «No realizado»).
- **Ajuste manual por Orden** («Ajustar la garantía de la Orden»): `GARANTIA_AJUSTAR`, 0 a 730 días, motivo, registro inalterable; el check-in posterior no lo pisa. **Administración no lo recibe por migración:** se configura desde Permisos al desplegar (aprobado por el PO, §32.2 paso 9).
- **Entrega:** una garantía a definir no permite saltear el check-in (Equipos RT y Garantía RMA siguen sin pedirlo).
- **Equipos RT:** sin garantía comercial (0 días). El ajuste manual no se ofrece en la pantalla y el backend lo rechaza (aprobado por el PO el 16/12/2026).
- **Garantía RMA:** solo se reclaman trabajos realizados de una Orden con garantía única (un trabajo cancelado o no realizado no es elegible; las Órdenes anteriores conservan su criterio). La Orden RMA conserva el vencimiento original, sin check-in y sin extensión automática: vence ese mismo día, también si se entrega el último día. **El ajuste manual (`GARANTIA_AJUSTAR`, motivo y auditoría) es la única vía para extenderla**, como excepción comercial (aprobado por el PO el 16/12/2026). Sin vencimiento de referencia, los documentos dicen «Sin garantía de referencia».
- **Resultado del check-in obligatorio (decisión del PO del 16/12/2026):** en una Orden con garantía única, el check-in, el alta y la entrega exigen el resultado explícito. «Realizado» solo (frontend anterior en caché) nunca es Check-in OK: se rechaza con 422 y el aviso de actualizar la página, sin registrar nada; si coincide con un resultado explícito ya vigente es un reintento y no agrega nada. Las Órdenes anteriores (garantía por trabajo) conservan el check-in booleano.
- **Códigos de respuesta (decisión del PO del 16/12/2026):** en el check-in y los ajustes de garantía, 409 para un conflicto con una regla o con el estado de la Orden; 422 para datos inválidos o incompletos (motivo faltante, días fuera de rango, resultado faltante o contradictorio); 403 sin el permiso (`PERMISO_INSUFICIENTE`); 404 para una Orden inexistente. El resto de las acciones conserva el 409 de siempre ante la falta de permiso.
- **Vuelta atrás y nuevo despliegue:** con un ajuste manual, cada trabajo guarda los días ajustados en los dos plazos para que el backend anterior calcule lo mismo. Al volver a la versión nueva, un ajuste por trabajo y los trabajos agregados por el backend anterior se incorporan a la Orden. Su check-in (sin resultado) queda como registro anterior y no se reinterpreta: en una Orden abierta la garantía queda a definir y la entrega pide el resultado; en una que entregó el backend anterior rige la garantía que ese backend aplicó y documentó, calculada al leerla (§32.3). Una Garantía RMA que entregó el backend anterior conserva los días que le quedaban a la garantía original (corrección del 16/12/2026, hallada en el ensayo con el código real del backend anterior).
- **Documentos:** la Orden de Recepción y el comprobante de entrega muestran una línea «Garantía de la Orden» y el resultado del check-in. Los emitidos antes no cambian. Si la Orden de Recepción emitida muestra otra garantía u otro check-in, la Orden avisa para reemitirla.
- **Términos v3:** borrador en [`terminos-condiciones-v3-propuesta.md`](terminos-condiciones-v3-propuesta.md); se publica desde Configuración al desplegar (aprobado por el PO, §32.2 paso 8). Resuelve P-08 para las Órdenes nuevas.
- **Órdenes existentes:** conservan la garantía por trabajo y sus documentos (D-G15).
- **Pruebas:** `app/backend/tests/test_garantia_orden.py`, `test_garantia_orden_rma.py`, `test_garantia_orden_revision.py` (correcciones de la revisión: M1 a M4, B1 y B5), `test_garantia_orden_compatibilidad.py` (resultado obligatorio y casos de vuelta atrás), `test_garantia_orden_cobertura.py` (permisos del check-in, corrección en la entrega, garantía en el alta, parámetros copiados y vencimiento exacto, pedidos por la revisión independiente de las pruebas del 16/12/2026), `tests/postgres/test_garantia_orden_postgres.py` (vuelta atrás y nuevo despliegue, huellas de Órdenes anteriores, cuerpos del frontend anterior); frontend `tests/garantia-orden.test.ts` y `uat-entrega2-alta.test.ts` (actualizada). Resultados en [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md). La suite completa de `tests/postgres` sobre la integración final detectó dos pruebas sin adaptar, que se corrigieron sin quitar controles: `test_comprobantes_postgres.py` entrega con Check-in OK explícito y `test_uat_entrega2_postgres.py::test_el_alta_completa_se_guarda_y_se_relee` queda en el modelo anterior (garantía por trabajo), como su par sin PostgreSQL.

**Riesgos residuales:**

- **Convivencia de modelos:** las Órdenes abiertas al desplegar siguen por trabajo hasta cerrarse.
- **Vuelta atrás:** el backend anterior opera las Órdenes nuevas por trabajo con la copia; no ve el ajuste por Orden ni la causa del NO OK (quedan guardados). Si durante la vuelta atrás se ajustan distintos trabajos de una misma Orden con plazos distintos, al volver rige el ajuste más reciente: anotar esas Órdenes.
- **Integración con la Entrega 3:** dos avisos de Orden de Recepción desactualizada a unificar (§32.6).
- **WhatsApp:** la plantilla GARANTIA sigue oculta (D-G19).
## P-49. Entrega 5: dashboard operativo de Reportes (REQ022)

**Aprobado por el PO el 15/12/2026** (propuesta [`reportes-dashboard-propuesta.md`](reportes-dashboard-propuesta.md), decisiones D-E5-01 a 15). Decisión DEC-AJ-95 en `rt-rma-app` `spec/reportes-e5` (`35346ac`, local, sobre DEC-AJ-93 y 94). Rama `feat/reportes-e5`, reubicada sobre la Entrega 4 (orden de integración E3 → E4 → E5, decisión del PO del 16/12/2026).

**Estado: PUBLICADA EN UAT — PENDIENTE DE VALIDACIÓN FUNCIONAL PO.** Integrada en `mvp-v2` (PR #11, `ab14c1d`) y publicada en el UAT el 17/12/2026 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 34.7). Sin migraciones. Qué mide cada número: [`reportes-diccionario-indicadores.md`](reportes-diccionario-indicadores.md).

- **Reportes con dos pestañas** (D-E5-13): **Operativo**, por defecto, con el dashboard, y **Detalle**, con las diez tablas de siempre, sin cambios.
- **Bloques del dashboard:**
  - filtros de origen, técnico y tipo, que valen para todo, y período 7, 30 o 90 días o rango, solo para la evolución;
  - **Hoy** (Ingresadas, Cerradas con su desglose y las anuladas del día), comparado con ayer hasta el mismo horario (D-E5-07);
  - **Situación actual** (Pendientes y Listas para entregar, con las de Equipos RT listas para devolver a Gestión RT, D-E5-15);
  - evolución del período (ingresadas y cerradas, pendientes al cierre de cada día, semana o mes, y cinco cifras de resumen);
  - pendientes por etapa (D-E5-06) y por antigüedad, sin umbral (D-E5-08);
  - histórico paginado en la base, ordenable, con buscador, CSV sin datos personales (D-E5-11), «Técnico de la última ejecución» (D-E5-14) y enlace a la Orden para quien la puede consultar.
- **Cada número y cada barra son un drill-down** hacia el histórico, con la misma definición: el total listado coincide con el número tocado.
- **Seis endpoints de solo lectura** bajo `/api/reports/dashboard` (`options`, `summary`, `series`, `stages`, `orders` y `orders.csv`), con el permiso existente `REPORTES_CONSULTAR`. Agregación en PostgreSQL; la situación operativa se calcula solo para las Órdenes abiertas, con `application/situacion.py`. En el modo JSON responde la misma definición en memoria.
- **Permisos (D-E5-12).** No se crearon permisos ni se amplió la visibilidad de datos financieros: el dashboard no muestra importes. Decisión del PO del 15/12/2026, **modificada el 17/12/2026 al desplegar:** `REPORTES_CONSULTAR` queda para Coordinación RMA, Administración y Recepción (antes, solo Coordinación RMA y Administración), configurado desde Permisos ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 34.7). Efecto: el Técnico deja de ver Reportes, también la pestaña Detalle. DEC-AJ-95 en `rt-rma-app` `spec/reportes-e5-d12` (`a0c4647`).
- **Rendimiento,** medido en PostgreSQL local con datos sintéticos (100, 1.000 y 3.600 Órdenes; 3.600 son un año a 300 por mes). Con 3.600, la mediana más alta es la serie anual (unos 0,6 s); el resto, por debajo de 0,35 s. Los índices candidatos no mejoraron: sin migración. Criterio para revisarlo: [`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-45.
- **Pruebas:**
  - `app/backend/tests/test_reportes_dashboard.py` (23: cortes de Córdoba, baldes, tramos, etapas, KPI igual a su lista, una Orden contada una vez, ayer a la misma hora, filtros, sin datos privados, parámetros inválidos, permisos, fórmulas y tope del CSV, `instante` sin zona y un solo cálculo de situaciones en paralelo);
  - `tests/postgres/test_reportes_dashboard_postgres.py` (8: SQL contra la implementación en memoria con todos los filtros, ventanas y órdenes del histórico; coherencia por API; cancelaciones y anulaciones; garantía RMA como ingreso; CSV sin datos personales; privilegios de `rma_backend`; 403 con el permiso quitado);
  - `test_matriz_permisos.py`, con las seis rutas nuevas, y `test_e2_equivalencia.py`, con el recorrido del modo JSON autorizado por el PO el 15/12/2026;
  - `app/frontend/tests/reportes-dashboard.test.ts` (9).
  - Medición: `tests/postgres/medicion_dashboard.py` (manual, no corre con la suite).
- **Revisión independiente (15/12/2026), corregida:** fórmulas neutralizadas en el CSV y tope de 10.000 filas; `instante` sin zona y fechas o páginas fuera de rango responden 422; errores visibles aunque hubiera datos previos; gráficos de líneas navegables con el teclado; texto de la espera de las listas; un solo cálculo de situaciones con pedidos simultáneos; la búsqueda se limpia al tocar un número.
- **El prototipo** con datos ficticios (`prototipo-reportes.html` y `features/reportes/prototipo/`) se retiró; sus gráficos pasaron a `features/reportes/dashboard/`.

**Riesgos residuales:**

- **Situación con hasta 60 segundos de atraso** solo si cambia algo que no cambia la versión de la Orden, como la configuración: la memoria de situaciones se invalida en cada pedido con la huella de las Órdenes abiertas (P2-46).
- **`cerrada_en` de las Órdenes heredadas** del MVP JSON es el `updated_at` del cierre.
- **El CSV incluye el nombre del técnico** (personal de la empresa, no datos del cliente).
- **Filtros fuera de la URL:** al recargar la pantalla vuelven a los valores por defecto.
- **Sin etapa histórica:** los pendientes de días pasados solo se informan en total (D-E5-10).

## P-50. REQ007.6 — Precio no obligatorio en Nueva Orden

**Registrado por el PO el 16/12/2026. Desarrollo local autorizado por el PO el 16/12/2026: implementado en la rama `feat/p50-precio-pendiente` (desde `mvp-v2` `3dba549`). Validaciones finales del PO del 17/12/2026: commit local autorizado; la rama se publicó después en el PR #13, sin integrar. Revisión del PO del 20/12/2026 (DEC-AJ-98, ver más abajo) y cierre aprobado el 21/12/2026: commit local `57870ba` (spec `60d3411`), sin publicar. Decisiones funcionales: DEC-AJ-96 y DEC-AJ-98, que reemplaza a DEC-AJ-97 (`rt-rma-app`, rama `spec/p50-precio-pendiente`).** Definición corregida por el PO el 16/12/2026: el objetivo no es que un precio manual sustituya al precio de catálogo, sino que el precio deje de ser condición en todo el ingreso. Aclaración del PO del mismo día: el comprobante de recepción tampoco depende de que haya precios.

**Reglas aprobadas:**
- Se pueden crear Órdenes con reparaciones sin precio configurado.
- Se pueden crear Órdenes sin cargar ningún precio manual.
- La creación de la Orden no comprueba que exista un precio.
- El precio **indefinido** se distingue del precio **cero**.
- El precio se puede definir después.
- Se elimina cualquier bloqueo o mensaje de bloqueo por falta de precio durante el ingreso: la creación de la Orden, la emisión y la impresión del comprobante de recepción y la confirmación del ingreso por WhatsApp.

**Cómo se muestra una reparación sin precio:**
- Con el texto «Precio pendiente de definición».
- El precio indefinido nunca se toma como cero, ni en la reparación ni en los totales.
- Si hay reparaciones con precio y otras sin precio, el importe conocido se muestra como total estimado parcial, con la indicación de que hay precios pendientes.

**Lo que no cambia:**
- DEC-AJ-12 y las reglas vigentes del precio manual: motivo, autorización y registro; se rechaza si hay precio de catálogo o en los tipos de precio único. No se pide que un precio manual reemplace un precio de catálogo.
- El Ajuste Comercial.
- Los permisos actuales, incluido `PRECIO_MANUAL`.
- Los controles comerciales de las etapas posteriores.

**Implementación (16/12/2026, local, sin commit):**

- **Causa raíz.** El precio frenaba el ingreso en dos capas:
  - Nueva Orden (`altaUnaPantalla.ts`, `faltantesDelAlta`) pedía quitar la reparación sin precio o cargarle un precio.
  - El backend (`services/reparaciones.py`, `faltantes_para_ingreso`) no completaba el ingreso con un precio `PENDIENTE`.
  - Además, la autorización inicial chocaba con `exigir_precio_definido`, y la Orden de Recepción solo listaba trabajos autorizados. Sin ninguno autorizado, no se emitía.
- **Validaciones corregidas.**
  - `faltantes_para_ingreso` ya no mira el precio.
  - `completar_ingreso_inicial` no registra la autorización inicial de un trabajo sin precio.
  - `emitir_comprobante_ingreso`, `completar_ingreso` y la reemisión aceptan una Orden de Recepción que solo tiene trabajos con precio pendiente.
  - En Nueva Orden, sin `PRECIO_MANUAL` el campo de precio de una reparación sin precio configurado queda deshabilitado. La Orden se crea igual.
- **Almacenamiento: el modelo de datos no cambia.** La única migración, `20261217000100_p50_precio_pendiente.sql`, corrige una vista (ver «Consistencia financiera»). Se reutiliza el modelo existente:
  - Precio indefinido: origen `PENDIENTE` con importe 0, que no es un precio.
  - Precio definido en cero: cualquier otro origen con 0.
  - Precio mayor que cero: el importe.
  - El `CHECK` de `rma.detalle_version` ya garantiza que `PENDIENTE` vaya con 0.
  - La Orden de Recepción suma una lista aparte, `trabajos_precio_pendiente`, en el JSON del documento. Vacía por defecto, así que los documentos anteriores se leen igual.
- **Primera etapa posterior que exige el precio:** la autorización del trabajo (DEC-AJ-12, sin cambios). Desde el 20/12/2026 (DEC-AJ-98) esa autorización es automática al definirse el precio.
  - El trabajo sin precio no cuenta para la factibilidad y no se ejecuta. La Orden muestra «Precio pendiente de definición».
  - Se define con «Definir precio», tomando el precio de la configuración o un precio manual con `PRECIO_MANUAL` y motivo.
  - *Reemplazado el 20/12/2026 por DEC-AJ-98 (se conserva como historia).* **Revisión del PO del 17/12/2026 (P-19, DEC-AJ-97), ampliada en las validaciones finales:** definir el precio no es la aceptación del cliente. Un trabajo que se incorporó sin precio, en cualquier momento (en el ingreso, con la carga abierta o con «+ Trabajo» después de cerrarla), al definirse queda pendiente de la autorización del cliente. Da igual el rol que defina el precio y si es el de la configuración, uno manual o el de «Otros». También aplica cuando el precio se redetermina por un cambio de modelo o se modifica después (REQ011).
  - Si el precio se define antes de emitir la Orden de Recepción (flujo por pasos), figura en ella y el cliente lo autoriza al aceptarla: es su decisión (registrada con el canal), no la autorización de Recepción.
  - Lo decide la primera definición del trabajo (`se_incorporo_sin_precio`), dentro de la condición común de la autorización automática (`se_autoriza_al_definirse`): vale para todos los caminos sin duplicar la regla.
  - El cliente lo autoriza o rechaza con el circuito existente («Autorizar o rechazar trabajos»). Autorizado, sigue a factibilidad, recursos y ejecución.
  - Un trabajo que se incorporó con precio conserva DEC-AJ-23: el de Recepción queda autorizado al agregarlo, y también si un cambio de modelo le quita el precio y después se lo devuelve o se define.
- **Visualización** en Nueva Orden, el detalle, Cobros, el panel, la Orden de Recepción (vista y PDF) y las variables `{total}`/`{saldo}` de WhatsApp:

  | Caso | Se muestra |
  |---|---|
  | Todos los precios definidos | El total habitual |
  | Algunos definidos | «Total estimado parcial», que suma solo los definidos, con el aviso «Hay precios pendientes de definición». El saldo también es parcial. |
  | Ninguno definido | «Pendiente de definición», nunca $0 |
  | Precio definido en cero | $0 |

  - Una Orden con precios pendientes no figura «Pagada» ni «Cuenta saldada».
- **«Otros» sin precio (revisión del PO del 17/12/2026):**
  - En Nueva Orden y al agregarlo, «Otros» puede quedar con «Precio pendiente de definición». La descripción sigue siendo obligatoria.
  - Su precio se carga después con «Definir el precio del trabajo»: solo el importe, sin motivo, como al agregarlo (BR-REP-047). Pedir un motivo o no informar el precio se rechaza.
  - Lo cargan Recepción, quien registra la decisión del cliente o quien tiene `PRECIO_MANUAL`. El técnico no, igual que no carga «Otros».
  - Definido el precio, queda autorizado (DEC-AJ-98; antes lo autorizaba el cliente, DEC-AJ-97).
- **Consistencia financiera (revisión del PO del 17/12/2026):** la situación financiera distingue cuatro casos.

  | Caso | Situación financiera | Estado de pago |
  |---|---|---|
  | Sin movimientos | `SIN_MOVIMIENTOS` | Pendiente |
  | Saldo pendiente, con o sin pagos | `SALDO_PENDIENTE` | Parcial o Pendiente |
  | Saldo parcial en cero con precios pendientes | `SALDO_PARCIAL_CERO`, con el aviso «Lo definido está pagado…, la cuenta no está saldada» | Parcial |
  | Cuenta saldada (sin precios pendientes) | `SALDADA` | Pagado |

  - La vista de conciliación `v_orden_saldo` aplica la misma regla (migración `20261217000100`, [`postgresql/diseno-fisico.md`](postgresql/diseno-fisico.md)).
  - El reporte operativo informa cuántas Órdenes abiertas tienen precios pendientes y muestra el saldo como «Saldo pendiente parcial».
  - No se modifican datos históricos.
- **Cierre financiero y entrega (validaciones finales del PO del 17/12/2026), verificados de punta a punta:**
  - Con trabajos vigentes de precio pendiente la Orden no llega a la entrega: el control técnico (PROC-REP-220) exige que todos los trabajos vigentes estén terminados y REPARACION_LISTA exige su control. Un trabajo sin precio no se autoriza ni se ejecuta. No es un bloqueo nuevo.
  - Se destraba con los recorridos existentes: definir el precio (queda autorizado, DEC-AJ-98) o cancelarlo.
  - Como defensa explícita, `cierre_financiero_resuelto` y `condicion_entrega_cumplida` no aceptan un saldo parcial de cero con precios pendientes, y el motivo lo dice.
  - Con lo definido pagado no se registran más pagos (restricción sin cambios); el mensaje dice «lo definido está pagado; falta definir precios» en lugar de «la cuenta está saldada».
  - Cancelación, desistimiento y devolución del equipo y del dinero no cambian.

  | Recorrido | Resultado |
  |---|---|
  | Saldo parcial cero con precios pendientes | Estado Parcial; sin control, sin REPARACION_LISTA y sin entrega; no es cierre financiero |
  | Pagos con precios pendientes | Saldo pendiente, estado Parcial |
  | Saldo a favor provisorio (seña antes de los trabajos) | Saldo a favor, sin cierre; al definir el precio el saldo cambia de signo; si el cliente desiste, el crédito es definitivo y se devuelve |
  | Todos los precios definidos y saldo cero | Pagado, Saldada y se entrega, como siempre |
  | Definición posterior de un precio | Queda autorizado (DEC-AJ-98); se ejecuta, se cobra y se entrega |
  | Cancelación del trabajo sin precio | Saldada; control, REPARACION_LISTA y entrega |
  | Desistimiento del presupuesto (antes, rechazo) | El trabajo se cancela y se entrega lo hecho |
  | Desistimiento y devolución | Orden anulada, trabajo cancelado, equipo devuelto, seña devuelta y cierre (EVT-REP-999) |

- **Impacto.**
  - Los Reportes de la Entrega 5 no muestran importes (D-E5-11).
  - Los pagos conservan su tope de saldo.
  - Las garantías y el check-in no cambian.
  - La matriz de precios y los permisos no cambian.
  - Las Órdenes abiertas no se modifican. Completan los precios con las funciones existentes y, si su ingreso estaba trabado por el precio, ahora pueden completarlo.
  - Los documentos ya emitidos no cambian.
- **Pruebas:** `tests/test_p50_precio_pendiente.py`, `tests/test_p50_cierre_y_entrega.py`, `tests/test_autorizacion_segun_quien_agrega.py` (expectativa cambiada por DEC-AJ-97 y después por DEC-AJ-98), `tests/test_dec_aj_98_autorizacion_automatica.py`, `tests/postgres/test_p50_precio_pendiente_postgres.py` (incluye la firma de la vista, sus permisos, la vuelta atrás y la idempotencia) y `app/frontend/tests/p50-precio-pendiente.test.ts`. Resultados en [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md).

**Riesgos y decisiones abiertas:**
- **Seña con precios pendientes.** Una seña cobrada antes de cargar trabajos sin precio deja el saldo negativo: la Orden figura con saldo a favor y la devolución queda habilitada. En Cobros el aviso dice «provisorio: hay precios pendientes de definición». No se cambiaron las reglas de pagos ni de devolución (decisión del PO). El caso solo se da por la API o por el flujo por pasos.
- **Órdenes en curso al desplegar.** Ver «Órdenes abiertas que esperan la autorización» en la revisión del 20/12/2026.
- **Pago anticipado de un trabajo sin precio.** Con lo definido pagado, el cliente no puede adelantar dinero para un trabajo de precio pendiente hasta que se defina (restricción de pagos sin cambios).
- **Trabajos del Taller con precio pendiente.** No se listan en la Orden de Recepción, igual que antes. No se agregan a un comprobante ya emitido (decisión del PO).
- **Sin reemisión automática.** La Orden de Recepción no se vuelve a emitir sola al definir un precio; la reemisión manual sigue disponible (decisión del PO).
- **Seña por API.** Con todos los precios pendientes, el alta falla y se revierte porque el pago supera el saldo. Se mantienen las restricciones de señas y pagos (decisión del PO). El frontend no envía seña.
- **Migración pendiente.** `20261217000100` está probada solo en local. Aplicarla en la UAT o en producción requiere autorización. Procedimiento y vuelta atrás en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md). Un respaldo tomado antes de aplicarla solo se restaura sobre una base sin ella (`restaurar.sh` exige las mismas migraciones).

### Revisión del PO del 20/12/2026: la autorización del cliente deja de ser una etapa bloqueante (DEC-AJ-98)

**Decisión del PO del 20/12/2026, antes de integrar el PR #13.** Modifica expresamente su decisión del 17/12/2026 (DEC-AJ-97), que exigía la autorización del cliente cuando un trabajo sin precio recibía después su precio. Implementación local autorizada; sin commit, push, integración ni despliegue.

**Reglas:**
- Solo Cliente Externo; RT Interno y Garantía RMA no exigen la autorización.
- Un trabajo con precio queda autorizado al confirmarse el ingreso o al definirse. Da igual quién lo agrega (Recepción o el Taller) y cuándo (en el ingreso, después o durante la reparación).
- Un trabajo sin precio no bloquea la Orden ni la Orden de Recepción. Queda «Precio pendiente de definición» y, al definirse el precio, queda autorizado sin otra autorización del cliente.
- Las redefiniciones de la evaluación técnica, los trabajos adicionales y la modificación de un precio (REQ011) no piden una autorización nueva.
- Si el cliente no quiere un trabajo:
  - sin precio, se cancela el Detalle;
  - ya autorizado, se registra su desistimiento.
- No cambian:
  - los permisos de definición del precio, la matriz de precios, DEC-AJ-12 y el Ajuste Comercial;
  - la evaluación técnica, la factibilidad, los recursos, las reservas, la ejecución, los cobros y la entrega.
- Las autorizaciones y decisiones ya registradas no cambian.

**Implementación:**
- **Regla única.** La política del origen tiene un parámetro nuevo, `autoriza_trabajos_al_definirse` (`domain/politicas.py`), activado en Cliente Externo. La regla vive en `se_autoriza_al_definirse` y `autorizar_al_definirse` (`services/autorizacion_cliente.py`) y la usan todos los caminos: 070, 075, 085, 127, 128, definir, modificar y redeterminar el precio.
- **Cómo se registra la autorización.**
  - Trabajo de Recepción: origen `TRABAJO_DE_RECEPCION`, como hasta ahora.
  - Resto: origen nuevo `AUTOMATICA`.
  - En los dos casos, sin canal, con el usuario y la fecha, y en el historial con ACC-REP-086.
- **Situación y tablero.** Situación nueva `PRECIO_PENDIENTE` («Precio pendiente de definición») cuando lo único pendiente son precios. El tablero de Reportes suma la etapa «Precio pendiente de definición».
- **Documentos.** El rótulo es «Automática, con precio». La leyenda de la Orden de Recepción ya no habla de la autorización del cliente; cambia solo en las emisiones nuevas.
- **Migración `20261220000100_p50_autorizacion_automatica.sql`.** Necesaria porque los `CHECK` de `rma.decision_cliente` solo admiten `DECISION_REGISTRADA` y `TRABAJO_DE_RECEPCION`. Suma `AUTOMATICA` con las mismas condiciones que `TRABAJO_DE_RECEPCION`: sin canal y AUTORIZADO. Es idempotente, no toca datos y tiene vuelta atrás. No se aplicó en ninguna base.
- **Vuelta atrás funcional.** Desactivar `autoriza_trabajos_al_definirse` restituye la regla anterior. Con ese mismo mecanismo, el fixture `autorizacion_anterior_a_dec_aj_98` mantiene probados los recorridos de las Órdenes anteriores.

**Lo que queda obsoleto en las Órdenes nuevas:**
- La espera PROC-REP-129 por un trabajo con precio.
- La decisión del cliente (PROC-REP-046/047) y la bandeja «Autorizar trabajos del taller».
- La situación «Esperando autorización» y la etapa «Autorización» del tablero.
- Los textos que decían que el cliente o Recepción autorizan.

Se conservan solo para las Órdenes anteriores que todavía esperan la decisión. Si a uno de esos trabajos se le modifica o redetermina el precio, o se lo redefine, la definición nueva sigue DEC-AJ-98 y queda autorizada (a confirmar por el PO, ver «Decisiones abiertas»). Un trabajo del que el cliente pidió desistir no se autoriza solo.

**Órdenes abiertas que esperan la autorización (propuesta; el 20/12/2026 el PO eligió la opción B, preparada y sin ejecutar; no se modificó ningún dato):**
- **Opción A (recomendada para el despliegue):** mantenerlas en su circuito. Recepción las ve en «Autorizar trabajos del taller» hasta decidirlas, y al decidirlas siguen solas. No hace falta tocar datos.
- **Opción B:** regularizarlas una sola vez. Un script registraría una autorización `AUTOMATICA` para los trabajos con precio que esperan la decisión y continuaría su flujo como al autorizar. Se ejecutaría solo con autorización, después de un respaldo y con un conteo previo de solo lectura.
- En cualquiera de las dos, un trabajo sin precio de esas Órdenes queda autorizado al definirle el precio con la versión nueva.
- Después de regularizarlas o vaciarlas se podrían retirar la bandeja, la etapa «Autorización» y el formulario de decisión.

**Decisiones abiertas del PO:**
- ~~Tratamiento de las Órdenes abiertas (opción A u opción B).~~ Resuelto el 20/12/2026: opción B.
- ~~Transición en las Órdenes anteriores.~~ Resuelto el 21/12/2026: modificar, redefinir o determinar el precio aplica la autorización automática de DEC-AJ-98.
- ~~Rechazo de un trabajo sin precio.~~ Resuelto el 21/12/2026: se elimina del circuito de autorización, en la interfaz y en la API (con la regla nueva). Se mantienen la cancelación y el desistimiento.
- ~~Texto de la leyenda.~~ Resuelto el 21/12/2026: la leyenda aprobada de la Orden de Recepción (ver «Cierre conjunto implementado»).
- Texto nuevo de la leyenda de la Orden de Recepción con precios pendientes.
- Si se retiran del tablero y de la interfaz los elementos de la autorización cuando ya no queden Órdenes anteriores.
- **Redeterminación por cambio de modelo.** Con la carga de trabajos cerrada, un trabajo del Taller autorizado automáticamente conserva su precio y se marca «Precio de otro modelo», igual que uno de Recepción. Antes, mientras esperaba al cliente, tomaba el precio del modelo nuevo. Con la carga abierta y sin ejecuciones, sigue tomándolo.

### Decisiones del PO del 20/12/2026 para el cierre conjunto con REQ023 (P-51)

Aprobadas por el PO junto con el pedido del discovery de REQ023. De la lista anterior resuelven tres decisiones abiertas:
- el tratamiento de las Órdenes abiertas: opción B;
- la actualización de las leyendas: el texto todavía hay que redactarlo;
- el retiro de la bandeja y de la etapa de autorización.

Siguen abiertas otras tres:
- la transición;
- el rechazo de un trabajo sin precio por la API;
- la redeterminación por cambio de modelo.

Se ejecutan en el cierre conjunto; **todavía no se ejecutó la regularización ni se modificó ningún dato**.

1. **Regularización de las Órdenes abiertas que esperan la autorización (opción B):**
   - se autorizan automáticamente, con origen `AUTOMATICA`, los trabajos con precio definido;
   - se ejecuta solo con autorización, después de un respaldo y con un conteo previo de solo lectura.
2. **Trabajos sin precio:** los de esas Órdenes quedan pendientes de definición y se autorizan al definirse el precio.
3. **Cancelación y desistimiento:** se mantienen como operaciones independientes del circuito de autorización anterior.
4. **Leyenda:** se actualiza la de la Orden de Recepción (`LEYENDA_RECEPCION` y la leyenda con precios pendientes). El texto todavía hay que redactarlo.
5. **Bandeja:** se retira la de autorización («Autorizar trabajos del taller») cuando ya no queden Órdenes pendientes.
6. **Tablero:** la etapa de autorización se reemplaza por «Precio pendiente de definición».
7. **Verificación visual:** se verifican la apertura automática del comprobante y el acceso a WhatsApp.
8. **Vuelta atrás:** se analiza y se ensaya una vuelta atrás segura del origen `AUTOMATICA`. Hoy es funcional ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), §35.3), porque el backend anterior no lee ese origen.

**Cierre conjunto implementado (20/12/2026; commit local `57870ba`):**
1. **Regularización (opción B):** `application/regularizacion_autorizaciones.py` y `scripts/regularizar_autorizaciones.py`.
   - Usan la misma regla de DEC-AJ-98 (`autorizar_al_definirse` y `continuar_tras_autorizar`).
   - Por defecto es una vista previa de solo lectura. `--aplicar` exige la regla nueva activa. Es idempotente.
   - **No se ejecutó en ninguna base.** Procedimiento en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 36.4.
2. **Trabajos sin precio:** quedan pendientes y se autorizan al definirse (sin cambios).
3. **Cancelación y desistimiento:** independientes, sin cambios.
4. **Leyenda (aprobada por el PO el 21/12/2026):**
   - La Orden de Recepción con precios pendientes lleva el texto aprobado: «Los trabajos e importes indicados corresponden a las reparaciones registradas al momento del ingreso. Los precios pendientes de definición serán determinados posteriormente. El importe total podrá variar según los trabajos y repuestos necesarios.»
   - El visor y el PDF anteponen «No es un comprobante de pago.» a toda leyenda (así era antes), por eso no se repite al final.
   - El comprobante de custodia (`LEYENDA_RECEPCION`) no lista trabajos ni importes: solo deja de decir que «cada trabajo requiere la autorización del cliente» y queda «Este comprobante acredita la recepción del equipo en las condiciones indicadas.».
   - Solo cambia lo que se emita desde ahora.
4.1. **Rechazo de un trabajo sin precio (PO, 21/12/2026):** con la regla nueva, la API lo rechaza (409 `PRECIO_PENDIENTE`, con la indicación de cancelar el trabajo) y el formulario de decisión no lo lista. El desistimiento sigue exigiendo una autorización previa (sin cambios) y su mensaje ya no deriva al rechazo. Con la contingencia `RMA_AUTORIZACION_AUTOMATICA=false` rige el circuito anterior. Las decisiones registradas no cambian.
4.2. **Transición (PO, 21/12/2026):** en una Orden anterior que espera la decisión, modificar, redefinir o determinar el precio de un trabajo lo autoriza con DEC-AJ-98 (prueba `test_orden_anterior_al_determinar_el_precio_sigue_la_regla_nueva`).
5. **Bandeja:** «Autorizar trabajos del taller» se muestra solo con alguna Orden anterior que espera la decisión; vacía, se retira.
6. **Tablero y etapa de la Orden:**
   - «Precio pendiente de definición» reemplaza a «Autorización del cliente», que solo aparece mientras queden Órdenes anteriores pendientes;
   - la etapa de cada Orden se titula «Precio», salvo que tenga decisiones del cliente pendientes.
7. **Verificación visual:** apertura automática del comprobante y WhatsApp, en el cierre de pruebas ([`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md)).
8. **Vuelta atrás:** ahora es un ajuste, `RMA_AUTORIZACION_AUTOMATICA=false`, en una revisión de contingencia. Sigue leyendo las filas `AUTOMATICA` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 36.3).
- **Pruebas existentes cambiadas:** 22 casos en 9 archivos tenían como premisa la decisión explícita del cliente (o una Orden habilitada sin prioridad) y fallaban desde la revisión del 20/12/2026. Ahora corren con el fixture de la regla anterior (`autorizacion_anterior_a_dec_aj_98`), que cubre las Órdenes creadas antes del corte. Sus aserciones no cambiaron. Además cambiaron dos expectativas: la bandeja vacía ya no figura (`test_bandejas.py`) y la etapa vacía del tablero tampoco (`test_dec_aj_98_autorizacion_automatica.py`).
  - En PostgreSQL, por la misma causa, el mismo fixture se aplica a 5 casos: `test_autorizacion_recepcion_postgres.py` (1), `test_uat_entrega1_postgres.py` (1) y los tres de `test_p50_precio_pendiente_postgres.py` que siguen el circuito de DEC-AJ-97. El corpus de `tests/postgres/corpus_ordenes.py` se arma con la regla anterior, como ya hacía con los comprobantes de autorización (DEC-AJ-84). Hay una prueba PG nueva de la regla vigente (`test_dec_aj_98_definir_el_precio_lo_autoriza_y_se_relee`).
  - Por las decisiones del PO del 21/12/2026:
    - `test_documentos_custodia_entrega.py` ya no exige «No implica autorización de reparaciones»: exige que la leyenda acredite la recepción y que no diga que cada trabajo requiere la autorización del cliente;
    - `test_p50_precio_pendiente.py`: `test_rechazar_un_trabajo_sin_precio_sigue_permitido` se reemplazó por la regla nueva (el rechazo se niega y se cancela el trabajo), con la variante de la regla anterior bajo la contingencia;
    - la leyenda de precios pendientes exige el texto aprobado.
    - `test_p50_cierre_y_entrega.py::test_desistimiento_sin_pagos_cierra_al_devolver_el_equipo` cancela el trabajo sin precio en lugar de rechazarlo como decisión (lo que prueba, el cierre sin pagos al devolver el equipo, no cambió).
  - `test_reportes_dashboard_postgres.py` no se modificó: el escenario de REQ023 está en un archivo aparte.
  - Inventarios estructurales que se detienen ante una tabla nueva sin clasificar: `test_base_local.py` (de 92 a 94 tablas) y `supabase/tests/10_esquema.sql` (94 entidades, y 53 tipos de evento de negocio por EV-REP-053). Además se clasificaron las dos tablas nuevas en `scripts/inicializacion_uat.py` y en los scripts de `supabase/scripts/reinicio_uat/`.

## P-51. REQ023: edición de Órdenes entregadas con override administrativo

**Pedido del PO del 20/12/2026.** Por ahora se pidió solo el discovery y la propuesta de implementación. Número provisional: el 20/12/2026 se verificó en todos los worktrees `rt-rma-mvp*` que el último pendiente era P-50 y el último requerimiento REQ022.

**Estado: APROBADO FUNCIONALMENTE POR EL PO EL 21/12/2026, CON CONTROLES DE CIERRE RESUELTOS; COMMITS LOCALES `57870ba` (código) Y `bcea4f1` (`business/`).** Autorización de implementación del PO del 20/12/2026: decisiones 16.1 a 16.15, T-02, T-03 e I-03 aprobadas y D1 a D12 mantenidas (DEC-AJ-99, `rt-rma-app` `spec/p50-precio-pendiente` `60d3411`). Rama `feat/p50-precio-pendiente`, junto con el cierre de P-50. Sin push, integración, migraciones remotas ni despliegue. Pruebas finales: backend 3054 pasan y 29 omitidas; `tests/postgres` 966 pasan; frontend 708/708.

**Documentos:**
- [`req023-edicion-ordenes-entregadas-discovery.md`](req023-edicion-ordenes-entregadas-discovery.md): los 16 entregables del discovery;
- [`req023-matriz-reutilizacion.csv`](req023-matriz-reutilizacion.csv): 43 operaciones con las 18 columnas pedidas;
- [`req023-prototipo-edicion.html`](req023-prototipo-edicion.html): prototipo del discovery, con datos ficticios.

**Implementación:**
- **Política central del override** (`services/edicion_administrativa.py`). Un `ContextVar` acotado a la Orden, el usuario y la transacción.
  - `admite_cambios` y `admite_cambios_tras_la_entrega` reemplazan solo las restricciones por estado en `ordenes`, `pagos`, `precio_trabajo`, `descuentos`, `garantias`, `custodia` y `clientes`. Las validaciones de integridad no cambian.
  - `rol_por_override` es el permiso contextual (16.1, opción D), en un solo punto (`validar_alguno_de`).
  - Motivo opcional, con referencia automática (16.3).
  - Fecha efectiva de la entrega (16.7).
- **Comando compuesto** (`application/edicion_administrativa.py`):
  - Cada operación es el caso de uso de siempre, ejecutado sobre un contexto con capas en memoria de Órdenes y catálogo.
  - Una sola escritura al final: el stock acumulado y la Orden con la edición.
  - Vista previa sin escritura.
  - Versión esperada (409 `ORDEN_MODIFICADA`) y clave de idempotencia.
  - La edición se rechaza si algún caso de uso moviera el estado o el proceso.
  - Endpoints `POST /api/orders/{id}/administrative-edit` y `/preview`.
  - Operaciones:

    | Grupo | Operaciones |
    |---|---|
    | Datos | cliente, equipo, IMEI, ingreso, nota, check-in (con `aplicar_checkin`, 16.4) |
    | Trabajos | precio, trabajo realizado sin registrar (T-02), anulación (T-03), información de la Ejecución (T-05, solo en el detalle de la edición) |
    | Repuestos | devolución (I-01), repuesto usado sin registrar (I-03, sin stock negativo, 16.8) |
    | Dinero | pago (PARCIAL o FINAL por el saldo, 16.5), anulación, devolución, descuento o cortesía, reversión y corrección de ajustes |
    | Garantía | de la Orden y del trabajo |
    | Entrega | corrección (D-01, D-02) |
    | Documentos | reemisión del comprobante de entrega (X-01) y de la Orden de Recepción (X-02), manual (16.10) |
- **Servicios nuevos solo donde no había uno** (`services/correcciones_administrativas.py`): T-02, T-03 (reutiliza `_cancelar` y `_recalcular_ajustes`, con aviso de Garantía RMA vinculada, 16.11), I-03, D-01 y D-02.
- **Persistencia:** JSON y PostgreSQL. Tres migraciones aditivas, M1, M2 y M3 ([`postgresql/diseno-fisico.md`](postgresql/diseno-fisico.md)). La Orden sigue ENTREGADA y `cerrada_en` no cambia.
- **Reportes (16.7):** la fecha efectiva en JSON y PostgreSQL. Una edición no es una entrega ni un cierre nuevo.
- **Frontend:**
  - «Editar Orden», con el permiso y en una Orden entregada;
  - secciones para preparar cada corrección, la lista de cambios, el motivo opcional, «Revisar cambios» (vista previa) y «Guardar cambios»;
  - el historial de modificaciones y el aviso de documentos desactualizados (16.10).

  Los pagos y devoluciones posteriores (16.6) usan la misma edición con una operación.
- **Contingencia (16.13):** `RMA_EDICION_ADMINISTRATIVA=false` desactiva la edición y sigue leyendo todo lo guardado ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 36).
- **Fuera de alcance (decisiones del PO):** fotos (16.9), Órdenes RT devueltas (16.2) y notificaciones automáticas (16.15). Sin límite de antigüedad (16.14).
- **Pruebas:** `tests/test_req023_edicion_administrativa.py`, `tests/postgres/test_req023_edicion_postgres.py` y `app/frontend/tests/req023-edicion-administrativa.test.ts`. Resultados en [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md).

**Controles de cierre (aprobados por el PO el 21/12/2026), implementados:**
- **Permisos:** el comando de edición exige `ORDENES_CONSULTAR` además de `ORDEN_ENTREGADA_EDITAR`. La consulta se exige en el comando y no como requisito del catálogo, para que los dos se configuren por separado. Pruebas de API con sesión real (`tests/postgres/test_req023_permisos_postgres.py`): Administración y Recepción hacen la edición integral; sin consulta no se ve ni se edita, ni con la vista previa; Técnico no edita; los permisos se configuran por separado; el override no amplía permisos fuera de la edición.
- **Inventario (I-03):** reutiliza la selección de lotes de DEC-MI-10 (`estado_de_lotes`, `validar_salidas` y `SelectorLote` en la pantalla). Sale de un lote con saldo o del stock sin lote identificado, sin dejar negativos el disponible ni el lote. `estado_de_lotes` ahora cuenta todas las Órdenes con movimientos del insumo; antes contaba solo las que tenían una RESERVA, y con los datos existentes es el mismo conjunto. Pruebas de stock negativo con reservas y de lotes.
- **P2-47, una corrección se corrige otra vez (revisión del PO del 24/12/2026):** un repuesto registrado por una edición (`CONSUMO_POR_CORRECCION`) se devuelve en otra edición con la devolución de siempre (DEC-MI-10, operación `DEVOLVER_REPUESTO`, I-01): vuelve al lote del consumo, no supera lo consumido menos lo ya devuelto y el libro sigue conciliando. Sin mecanismos nuevos: el servicio `registrar_devolucion` y el trigger del libro aceptan como origen un `CONSUMO` o un `CONSUMO_POR_CORRECCION` (el trigger, dentro de la migración `20261221000300`, todavía no publicada; también exige el mismo insumo). La ruta de devolución de Inventario sigue sin tocar una Orden entregada. La API lista los consumos por corrección en `consumos_insumo` (campo `tipo`) y la pantalla de edición suma «Devolver un repuesto al stock», que no tenía (I-01 solo estaba en el backend). Inventario muestra el consumo por corrección con su etiqueta y como salida. Pruebas: 4 JSON (2 fallan sin el cambio), 1 PostgreSQL (trigger, conciliación, exceso rechazado y sin override rechazado) y 3 de frontend.
- **Corrección de ejecuciones (T-05):** la Ejecución registrada no cambia y no se crea otra. El dato corregido se valida (técnico existente, activo y con `EJECUCION`; fechas con zona, no futuras, inicio antes del fin) y se consulta como dato vigente (`correccion_vigente` en la API y «Dato vigente» en el detalle). Los reportes atribuyen la Orden al técnico vigente, en JSON y en PostgreSQL.
- **Reportes:** la fecha de cierre en JSON es la registrada (`entrega.fecha`, el instante que PostgreSQL guarda en `cerrada_en`) o la efectiva corregida. La equivalencia con PostgreSQL la prueba `tests/postgres/test_req023_reportes_postgres.py`.
- **Auditoría:** el detalle JSONB usa una lista cerrada de campos. Una prueba con PIN cargado verifica que no aparecen el PIN ni credenciales.
- **Contingencia:** ensayo local completo de compatibilidad, vuelta atrás y redespliegue ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 36.5).

**Riesgos residuales:**
- La huella de concurrencia es la de la Orden completa: cualquier cambio en otra pestaña obliga a recargar.
- El backend desplegado (`ab14c1d`) no lee las Órdenes con los valores nuevos (comprobado en el ensayo): una vez que existan, la vuelta atrás es la revisión de contingencia, nunca `00077-tuz`.
- La corrección del inicio o el fin de una ejecución no cambia el orden con que los reportes eligen la «última» ejecución (usa el inicio registrado, igual en JSON y en PostgreSQL).

**Revisión independiente (20/12/2026), corregida:** sin hallazgos graves. Se resolvieron los 12:
- la versión devuelta tras guardar en PostgreSQL no coincidía con la siguiente lectura: ahora se persiste la fecha del dominio, el override usa el `xid8` de la transacción y la Orden se relee al guardar (prueba PG de dos ediciones seguidas);
- el script de regularización ignoraba el interruptor de contingencia;
- faltaban campos en el detalle de los cambios (receptor, retiro por otra persona, observación del check-in, versión de documentos);
- I-03 validaba contra el stock físico y no contra el disponible;
- el desempate de la fecha efectiva en los reportes no respetaba el orden de las correcciones;
- `PRECIO_MANUAL` no pasaba por el override en `actor_valido`;
- T-05 tomaba el valor anterior del pedido y no de la Ejecución registrada;
- datos malformados respondían 500 y no 422;
- la detección de la transacción del override no era robusta (ahora `xid8`);
- `version_nueva` quedó documentada como reservada;
- la regularización recalcula las candidatas por Orden, junta los errores y exige un usuario activo;
- la heurística de `cerrada_en` en JSON se aceptó como riesgo residual (arriba).

## P-52. Indicador de consumo por insumo del reporte operativo

**Registrado por el PO el 24/12/2026, al aprobar el cierre de P2-47. Pendiente específico: no amplía la iteración de P-50 y P-51 sin aprobación.**

- **Hoy.** `reporte_operativo` (`application/consultas_operativas.py`, `consumo_insumos`) suma solo los movimientos `CONSUMO`. No incluye los `CONSUMO_POR_CORRECCION` de la edición de Órdenes entregadas (REQ023, I-03) ni resta las `DEVOLUCION` (DEC-MI-10, I-01 y P2-47). El `DESPERDICIO` tampoco entra. Es así desde antes de REQ023.
- **A revisar con el PO.**
  - Qué mide el indicador: lo consumido en bruto o lo neto de devoluciones.
  - Si los consumos por corrección cuentan en el período de la corrección o en el de la Orden.
  - Si el desperdicio va aparte.
  - Si hace falta un indicador equivalente en el dashboard de Reportes (REQ022).
- **Al implementar.**
  - Reutilizar los tipos que ya clasifican el libro: `services/lotes.py`, `CONSUMOS_DEVOLVIBLES`.
  - Probar la equivalencia en JSON y en PostgreSQL.
  - Avisar que cambian los totales históricos del reporte.

## P-53 a P-56. Requerimientos de la reunión del 22/12/2026

**Discovery del 28/12/2026, resuelto por el PO el mismo día; cierre técnico conjunto aprobado el 29/12/2026 (D1 a D5 y C-02); cierre funcional y técnico aprobado el 30/12/2026, con correcciones finales; commits locales `fe06e89` (código) y `be4d58e` (`business/` desde `rt-rma-app` `626a96a`), sin push:** [`reunion-2212-discovery.md`](reunion-2212-discovery.md), secciones «Resolución del PO e implementación» y «Cierre técnico conjunto». P-53, P-54 y P-56 están implementados en local (`feat/pen-reunion-2212`, sin commit); P-55 queda postergado. Se publican junto con P-50 y P-51 en un despliegue conjunto, con nueva línea base, respaldo y ventana: el despliegue de la sección 36 de `DESPLIEGUE_UAT.md` quedó suspendido el 26/12/2026 por actividad operativa, sin cambios en el UAT.

| N.º | REQ | Decisión | Estado |
|---|---|---|---|
| P-53 | REQ024, indicador «Es una garantía» (también en el alta de Equipos RT, D3) | DEC-AJ-100 | Implementado en local |
| P-54 | REQ025, reclasificación a Cliente Externo, con la definición abierta o cerrada mientras no haya comenzado la ejecución (D1); desmarca el indicador (D4) | DEC-AJ-101 | Implementado en local |
| P-55 | REQ026, firma del comprobante de entrega | DEC-AJ-102 (reservada; ABI-62) | Postergado |
| P-56 | REQ027, PIN en la impresión de la versión vigente del comprobante de ingreso (D2, D5), con aviso si no se puede recuperar | DEC-AJ-103 (modifica DEC-AJ-85, punto 3) | Implementado en local |

**Pendientes de configuración (registrados el 28/12/2026; C-02 ampliado el 29/12/2026; sin aplicar):**
- **C-01.** Roles de Técnico y Coordinación RMA para Brenda, desde Configuración, con autorización, en la ventana del despliegue conjunto. Un usuario puede tener varios roles.
- **C-02.** Check-in OK 180 y NO OK 30 (definido por el PO el 28/12/2026 y ampliado el 29/12/2026): `GARANTIA_CHECKIN_OK_DIAS` = 180 desde Configuración; NO OK ya vale 30. Rige para las Órdenes nuevas y, con la regularización `scripts/regularizar_garantias.py` (vista previa por omisión, idempotente, auditada con ACC-REP-090), para las Órdenes abiertas de Cliente Externo sin garantía otorgada ni ajuste manual. No cambian las garantías entregadas, los ajustes manuales, los vencimientos originales de las Garantías RMA ni los documentos emitidos (DEC-AJ-93, punto 22). **El parámetro y la regularización no se aplicaron en ningún entorno remoto**; se ejecutan con autorización (`DESPLIEGUE_UAT.md`, sección 37). El detalle está en el discovery.

## Nota técnica: `capacidad` como texto

`Equipo.capacidad` se guarda como texto libre (por ejemplo «256 GB», copiado del catálogo de Ventas en las Órdenes anteriores). Se mantiene así por compatibilidad con las Órdenes existentes.

Al migrar a PostgreSQL conviene normalizarla, sin eliminar el campo ni el color:

- Una columna numérica en GB (`capacidad_gb`), con 1 TB = 1024 GB.
- La conversión de los valores existentes («128 GB», «1 TB»). Lo que no se pueda convertir queda en una columna de texto original para revisarlo, sin inventar valores.
- La validación de P-01 (obligatoria en RT_INTERNO) sobre la columna normalizada.

## Nota técnica: doble escritura de la Orden al cerrar una reparación

Riesgo anterior a P-06, detectado en la revisión del override (29/10/2026). Al cerrar una Ejecución, la Orden se guarda dos veces dentro de la misma operación:

1. Al aplicar el inventario (PROC-REP-210): primero el stock y después la Orden; si falla la Orden, el stock se restaura.
2. Después de recalcular la situación (PROC-REP-211).

Si falla solo la segunda escritura, la Orden queda con el inventario aplicado y sin el paso 211. Reintentar el cierre responde 409 porque la Ejecución ya está terminada. No se reprodujo sin forzar un fallo de disco.

**Falta.** Resolverlo con una transacción única (stock y Orden) al migrar a PostgreSQL.

## Nota técnica: foto subida cuya registración falla

Registrado en E1 de la integración con PostgreSQL (03/11/2026). Agregar una foto la sube primero al almacenamiento (GCS) y después la registra en la Orden, a propósito fuera de la transacción: una subida lenta no retiene bloqueos. Si la registración falla (Orden cerrada en el medio, conflicto, error de la base), la imagen queda en el bucket sin Orden.

Hoy la cubre la limpieza de huérfanas (Administración, `POST /api/maintenance/photos/cleanup`), que solo borra imágenes de más de una hora que ninguna Orden usa.

**Falta.** Tarea separada, no incluida en E1: borrar la imagen enseguida cuando la registración falla (compensación de mejor esfuerzo, fuera de la transacción), sin tapar el error original y conservando la limpieza como red.
