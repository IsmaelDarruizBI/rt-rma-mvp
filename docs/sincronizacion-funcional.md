# Sincronización de la copia funcional (DC02)

`rt-rma-app` es la fuente única de la definición funcional. En este repositorio, `business/` es una **copia generada** de un commit exacto de esa fuente. No se edita a mano.

| Ítem | Valor |
|---|---|
| Fuente | `rt-rma-app`, rama `spec/uat-ajustes-e1` (DEC-AJ-80 a 82: ajustes del UAT de la entrega 1.1, REQ001.1, 005.1 y 010.1, implementados en `feat/uat-ajustes-e1-1`; completan DEC-AJ-75, DEC-MI-15, DEC-MI-07, DEC-AJ-06 y DEC-AJ-79, y resuelven ABI-41 para los datos del equipo; DEC-AJ-75 a 79: ajustes del UAT de la entrega 1, REQ001, 003, 005, 010 y 011, implementados en `feat/uat-ajustes-e1`; modifican DC31 y DEC-AJ-01 (3)), sobre `spec/conciliacion-inventario` `e4307da`, publicada (DEC-AJ-59 a 74: conciliación de inventario con el PDF del recuento, conciliación parcial automática y ajuste por cantidad contada, implementadas en `feat/conciliacion-inventario`), sobre `spec/catalogo-productos-v2` `620176e`, publicada (DEC-AJ-58 del 02/12/2026: matriz editable de precios por modelo en Configuración → Precios, implementada; DEC-AJ-14 actualizada el 01/12/2026: requisitos del Tipo solo por categoría de Repuestos, implementada; DEC-AJ-57: cierre del catálogo, implementada; DEC-AJ-51 a 56: catálogo de productos v2 y VAL-41, implementadas; DEC-AJ-01 a 09: ajustes funcionales del feedback de UAT, las nueve implementadas; DEC-AJ-10 a 14: iteración 2, las cinco implementadas; DEC-AJ-15 a 22: iteración 3, las ocho implementadas; DEC-AJ-23 a 25: correcciones VAL-12 a VAL-16, las tres implementadas; DEC-AJ-26 y 27: flujo de ingreso VAL-17 y VAL-18, implementadas; DEC-AJ-28 a 30: alta sin trabajos VAL-19 a VAL-21, implementadas; DEC-AJ-31 a 34: catálogo de reparaciones Tipo → Variante → Modelo, implementadas; DEC-AJ-35 a 38: catálogo maestro de modelos y reutilización de Tipos, implementadas; DEC-AJ-39 a 41: VAL-30 a VAL-32, implementadas (DEC-AJ-40 confirma lo vigente); DEC-AJ-42 y 43: VAL-35, implementadas; DEC-AJ-44 a 47: inicialización limpia de UAT 1, Categoría obligatoria y Multimarca general, implementadas, que cierran ABI-54 a 56; DEC-AJ-48: usuarios, roles y contraseñas desde Configuración (VAL-37), implementada; DEC-AJ-49 y 50: observación opcional en la Orden de un Equipo RT (VAL-39) y cabecera institucional de los comprobantes (VAL-40), implementadas; sobre `spec/configuracion-v2` `7fb75cd`, publicada: DEC-CFG-01 a 08 y ABI-53 sobre `spec/reparacion-rt`: DEC-RT-01 a 07 y BR-REP-050 sobre `spec/ux-recepcion`: decisiones DEC-UX-01 a 14 sobre `spec/macro-integral`: DEC-MI-01 a 16, V1.4 con DC31, DEC-IT1-01 a 05 y la etiqueta `v1.4-baseline`) |
| Commit de origen | `44aa3baea116050ee0f2a4e493269a0f1009cd50` |
| Referencia oficial vigente | `spec/uat-req012` `44aa3ba`, en forma temporal (REQ012, aprobado el 10/12/2026 y ampliado el 11/12/2026; rama publicada de `rt-rma-app`, sin integrar; antes `spec/uat-ajustes-e2` `7fd1580`, registro autorizado el 10/12/2026, entrega 2; antes `spec/uat-ajustes-e1` `956a343`, entregas 1 y 1.1, autorizada el 09/12/2026; antes `spec/conciliacion-inventario` `e4307da`, aprobada el 02/12/2026). `main` de `rt-rma-app` divergió y no se integra hasta la reconciliación ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-32) |
| Contenido funcional aprobado | `b6cc3a5` (DC01, 24/10/2026) |
| Manifiesto | `business/FUNCTIONAL_SOURCE.json`: repositorio, commit, etiqueta y SHA-256 de cada archivo |
| Sincronizado | 11/12/2026, `44aa3ba` (DEC-AJ-87 ampliada: la Orden de Equipos RT entra sola a la cola con prioridad 4 - Normal al habilitarse, sin comprobante de ingreso; las ya habilitadas sin prioridad no entran solas; anotaciones en BR-REP-034 y BR-REP-050; ABI-21 queda para la garantía RMA); antes, 10/12/2026, `9ed32b6` (DEC-AJ-87, REQ012: el Técnico crea las Órdenes de Equipos RT con el permiso propio «Crear Órdenes de Equipos RT», separado del de clientes externos, consulta los Productos y define los trabajos; anotación en BR-REP-050); antes, 10/12/2026, `7fd1580` (DEC-AJ-85 modificada: Administración también carga, modifica y elimina el PIN); antes, 10/12/2026, `e311040` (DEC-AJ-83 a 86: Nueva Orden en una sola pantalla con alta atómica; la Orden de Recepción como documento principal, sin nuevos comprobantes de autorización y con los históricos conservados; PIN de desbloqueo opcional, cifrado y editable, borrado al entregar, devolver o si el equipo no se recibió; repuestos fuera de la parametrización, también durante la ejecución; D6 pendiente); antes, 09/12/2026, `956a343` (DEC-AJ-80 a 82: anular la Orden en un paso con el cliente y «Cliente confirma y luego cancela» predeterminados; datos del equipo editables hasta la entrega con la recepción confirmada; «Ver solicitud» al armar la orden de compra); antes, 09/12/2026, `31c3215` (DEC-AJ-75 a 79: anular la Orden sin esperar la devolución, con quién la pidió; historial oculto para Recepción; datos del cliente desde cualquier Orden; precio modificable hasta la entrega con la aceptación separada; solicitudes de compra con stock actual y acumuladas); antes, 07/12/2026, `e4307da` (DEC-AJ-72 a 74: `CONC-0000` sin incorporar los SKU pendientes, ajuste individual por cantidad contada y conciliación parcial automática); antes, 02/12/2026, `5a8fd23` (DEC-AJ-59 a 71: conciliación de inventario con el PDF del recuento, con fecha efectiva de corte, ausentes en cero, exclusiones auditadas, una sola confirmación todo o nada, PDF original y snapshot, `CONC-0000` como carga inicial única, y las exclusiones como datos operativos en el reinicio del UAT); antes, 02/12/2026, `620176e` (DEC-AJ-58, D-58.8: la matriz replica el orden de filas y columnas de la planilla «Precios APPLE»); antes, 02/12/2026, `678451d` (DEC-AJ-58: matriz editable de precios por modelo, con guardado agrupado por la importación y control optimista de ediciones concurrentes); antes, 01/12/2026, `594b81a` (DEC-AJ-14 actualizada: los requisitos de un Tipo de Reparación son solo categorías de Repuestos con su cantidad, sin SKU fijo; el repuesto concreto se elige en el trabajo y los previstos concretos existentes se conservan); antes, 01/12/2026, `adf6fe0` (DEC-AJ-57: Batería y Batería autoprogramable como categorías distintas, tabla maestra con SKU y nombre originales, saldos iniciales desde el inventario declarado y conciliación con las compras); antes, 30/11/2026, `06f8e9d` (DEC-AJ-51 a 56: Producto → Clase → Categoría, compatibilidades de Repuestos aprobadas y pendientes, cambio de Clase con historial, reglas de stock por Clase, importación del catálogo normalizado y VAL-41); antes, 30/11/2026, `8dc367e` (DEC-AJ-50: acento violeta institucional, provisional `#6D28D9`, en lugar del naranja); antes, 30/11/2026, `2640a9e` (DEC-AJ-49 ampliada: la observación de un Equipo RT también es opcional al corregir los datos del ingreso, P-29); antes, 30/11/2026, `0c36afa` (DEC-AJ-49: la observación de la Orden creada desde un Equipo RT es opcional; DEC-AJ-50: cabecera institucional única para los comprobantes nuevos, con solo los datos cargados, y los emitidos antes sin cambios); antes, 29/11/2026, `1d7fd3f` (DEC-AJ-48: temporal aleatoria en todos los entornos, UAT incluido); antes, 29/11/2026, `3abef0f` (DEC-AJ-48: Administración crea usuarios con rol y acceso, los edita, activa o desactiva y restablece su contraseña; cada usuario cambia la suya; la temporal obliga a cambiarla antes de operar); antes, 29/11/2026, `3782e24` (DEC-AJ-44 a 47: UAT 1 sin Órdenes anteriores ni Tipos heredados y con el catálogo aprobado, en una operación verificada; todo Tipo con su Categoría; Diagnóstico y Limpieza y mantenimiento solo como CR-016 y CR-017; Multimarca general con cualquier modelo no Apple; ABI-54 a 56 cerrados); antes, 29/11/2026, `ae1bd8a` (DEC-AJ-42 y 43: Diagnóstico y Limpieza y mantenimiento como Tipos del catálogo con Apple y Multimarca, depuración de Tipos heredados sin historial, todo o nada, y Configuración solo por Tipo general y Variante; ABI-54 a 56 abiertos); antes, 28/11/2026, `dc3ff68` (DEC-AJ-39 a 41: check-in desde la Orden y sin la pregunta del alta, precio histórico confirmado y combinación Tipo + Variante + Modelo en «+ Trabajo» y en el Detalle; anotaciones en BR-REP-045 y BR-REP-046); antes, 27/11/2026, `09d59f2` (corrección de la fecha de aprobación de DEC-AJ-35 a 38, que decía 28/11/2026; sin otros cambios); antes, 27/11/2026, `eb0bfbc` (DEC-AJ-38: reutilización de TR-003 y TR-004 por vínculos explícitos y Botón home solo para el iPhone 8 Plus); antes, 27/11/2026, `b44488b` (DEC-AJ-35 a 37: regla única de equivalencia de modelos, equivalencias versionadas de los productos de Ventas con el catálogo maestro y la Orden de Equipos RT con el modelo técnico; anotaciones en BR-REP-048 y BR-REP-050); antes, 27/11/2026, `74af25b` (iteración 2 del catálogo de reparaciones: matriz aprobada de 15 Tipos y 18 combinaciones, 405 compatibilidades Apple y listado de origen, en DEC-AJ-31 y 33); antes, 27/11/2026, `6e423e1` (DEC-AJ-31 a 34: jerarquía Tipo → Variante → Modelo sobre el Tipo de Reparación existente, compatibilidad Tipo + Variante + Modelo independiente de los insumos, carga inicial reproducible y Configuración por Tipo; anotaciones en BR-REP-015, BR-REP-040 y BR-REP-048); antes, 26/11/2026, `0a593ea` (DEC-AJ-28 a 30: «Buscar datos» completa el formulario, la Orden nueva de Cliente Externo se crea sin trabajos y queda «Requiere agregar trabajos», y la revisión técnica solo se solicita; anotaciones en BR-REP-020, BR-REP-026, HP-REP-001 y VAR-REP-001); antes, 25/11/2026, `403666a` (DEC-AJ-26 y 27: «Finalizar la definición» como acción principal y, en Cliente Externo, con el comprobante de ingreso y el ingreso a la cola en la misma operación; anotaciones en BR-REP-046, HP-REP-001 y VAR-REP-001); antes, 25/11/2026, `677a2db` (DEC-AJ-23 a 25: correcciones prioritarias VAL-12 a VAL-16, aprobadas e implementadas, con anotaciones en BR-REP-028, el texto de permisos predeterminados y los escenarios HP-REP-001, VAR-REP-001 y VAR-REP-010; la system action nueva ACC-REP-086 consta en la evidencia); antes, 25/11/2026, `0a9630d` (DEC-AJ-15 a 22: iteración 3 de los ajustes funcionales, VAL-01 a VAL-11, aprobadas e implementadas; la system action nueva ACC-REP-085 consta en la evidencia); antes, 24/11/2026, `2e93e9b` (estado de implementación: DEC-AJ-10 a 14 implementadas en la iteración 2, bloques 5 a 8; las system actions nuevas ACC-REP-083 y 084 constan en la evidencia); antes, 23/11/2026, `a2c64f3` (DEC-AJ-10 a 14: iteración 2 de los ajustes funcionales, bloques 5 a 8, aprobadas y sin implementar; ABI-53 cerrado y ABI-43 cerrado en parte); antes, 23/11/2026, `713a9b9` (estado de implementación: DEC-AJ-03 a 09 implementadas en la iteración 1, bloques 2 a 4); antes, 23/11/2026, `64a8583` (DEC-AJ-01 a 09: ajustes funcionales del feedback de UAT; DEC-AJ-01 y 02 implementadas, 03 a 09 sin implementar; ABI-41 cerrado en parte, para el IMEI); antes, 19/11/2026 (DEC-CFG-01 a 08: Configuración v2, implementada; ABI-53 abierto; estado de implementación de la etapa 1 de Reparación RT); antes, 18/11/2026 (DEC-RT-01 a 07 y BR-REP-050: especificación de Reparación RT, sin implementar; ABI-46 a 51 cerrados, ABI-52 abierto); antes, 16/11/2026 (DEC-UX-01 a 14: iteración de UX de Recepción, con ABI-44 y ABI-45 cerrados por DEC-UX-14 y 13); antes, 15/11/2026 (DEC-MI-16: tipo de equipo desde el catálogo de Ventas, ABI-42); antes, 13/11/2026 (macroiteración integral: DEC-MI-01 a 15); antes, 12/11/2026 (macroiteración: estado de implementación); antes, 11/11/2026 (iteración 1: DEC-IT1-01 a 05), 10/11/2026 (DC31, `ab928b6`) y 24/10/2026, rama `sync/functional-v1.4` |

## Qué contiene `business/`

- **V1.4**, la baseline vigente: proceso, reglas, Features, Scenarios y el registro de decisiones (`decisions/decision-log-v1.4.yaml`).
- **V1.3**, como histórico. Es el V1.3 original de la fuente, sin los cambios que el MVP le había hecho. Esos cambios están en V1.4:
  - responsables alternativos en 150 y 270;
  - 180 → 212;
  - nombres de 212 y 245;
  - textos de BR-REP-009 y BR-REP-018.
- **V1.2**, la baseline histórica aprobada; actores y schemas.

## Reglas

1. No editar `business/`. Un cambio funcional se hace en `rt-rma-app`, se revisa allí y se vuelve a generar la copia.
2. `npm run verify:functional-copy` falla si un archivo no coincide con su hash o si hay un archivo que el manifiesto no lista.
3. `.gitattributes` fija `business/** text eol=lf`. Así la copia coincide byte a byte con la fuente aunque `core.autocrlf` esté activo; el verificador normaliza igual los finales de línea.
4. Las diferencias entre la baseline y el producto se registran en `traceability/discrepancias-baseline-v1.4.md`. No se tratan como fallas de la copia.

## Volver a sincronizar

Con `rt-rma-app` clonado al lado (`../rt-rma-app`) y limpio:

```bash
# desde rt-rma-app: exporta business/ del commit indicado, nunca del working tree
npm run export:functional-copy -- --to ../rt-rma-mvp --commit <etiqueta o commit>

# desde rt-rma-mvp
npm run verify:functional-copy
node scripts/verify-functional-copy.mjs . --source-repo ../rt-rma-app --expect-commit <sha completo>
npm run validate:all
```

El exportador reemplaza `business/` y elimina los archivos que no están en el commit.

Después de exportar:

- actualizar el commit esperado en `verify:functional-copy:source` (`package.json`) y en esta página;
- revisar `traceability/discrepancias-baseline-v1.4.md`: `npm run validate:discrepancies` exige que cite el commit nuevo.

Hasta que `consolidacion/v1.4` y la etiqueta se publiquen en el remoto de `rt-rma-app`, la verificación contra la fuente solo funciona con el clon local.

## Herramientas de validación

Para no mantener implementaciones divergentes, los scripts compartidos son copias **idénticas** de `rt-rma-app` en `v1.4-baseline`:

- **Validadores:** `validate-process`, `validate-features`, `validate-references` y `validate-scenarios`.
- **Pruebas:** `test-scenarios`, `test-feature-scenario-mapping`, `test-commercial-closure`, `test-customer-decision` y `test-discover-scenario-candidates`.
- **Generadores:** `generate-mermaid`, `generate-process-viewer` y `discover-scenario-candidates`.
- **Verificador:** `verify-functional-copy.mjs`.
- **Librerías de `scripts/lib/`:** `process-model`, `process-core`, `feature-model`, `scenario-model`, `feature-scenario-mapping`, `scenario-discovery`, `origin-filter` y `detail-states`.

Si cambian en la fuente, se vuelven a copiar sin editarlas.

Propios de este repositorio:

| Script | Qué controla |
|---|---|
| `validate-traceability*.ts`, `test-traceability-global.ts`, `lib/traceability-global.ts` | Los grafos de `traceability/`; las identidades de negocio se comparan contra V1.4 |
| `test-end-events.ts` | V1.4 tiene dos fines: EVT-REP-999 (fin de una Orden, solo desde 268) y EVT-REP-998 (ingreso en garantía no admitido, solo desde 036). Los tres Happy Paths terminan en EVT-REP-999 y solo VAR-REP-038 termina en EVT-REP-998. El validador compartido acepta cualquier fin; esta prueba mantiene la garantía de los Happy Paths |
| `validate-baseline-discrepancies.ts` | Toda decisión con implementación pendiente y toda incorporación de UAT sin confirmar figura en la lista de discrepancias |

`test-consolidation.ts` y `validate-decisions.ts` no se copian. Validan el registro contra la documentación de consolidación de la fuente, que no se sincroniza. Su resultado lo garantiza el commit de origen, verificado por hash.

## Vistas generadas

- **V1.4:** `generated/mermaid` y `generated/viewer` (`repair-management-v1.4` y la vista de CLIENTE_EXTERNO). Son idénticas a las de la fuente.
- **V1.3:** se regeneraron desde el V1.3 original y se conservan como histórico.
- **V1.2:** sin cambios.
