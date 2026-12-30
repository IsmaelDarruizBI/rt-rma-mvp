# Rosario Tecno RMA — Diseño físico PostgreSQL

**Estado:** aplicado el 02/11/2026 en el proyecto Supabase DEV/UAT `rt-rma-db`, con las cargas operativas iniciales. El backend todavía no lo usa. Producción se crea más adelante.

**Fecha:** 02/11/2026.
- **Revisión 1:** primera versión del esquema.
- **Revisión 2:** auditoría previa a aplicar las migraciones.

**Fuentes:**
- Funcional: `rt-rma-mvp` `mvp-v2` `6516d4c`.
- Diseño lógico: `docs/postgresql/diseno-logico.md`, aprobado, con los ajustes J-1 a J-5.

**Instalación y migraciones:** `supabase/README.md`.

---

## 1. Resumen

| Concepto | Valor |
|---|---|
| Esquema | `rma`, no expuesto por la API de datos de Supabase |
| Tablas | 45, las del diseño lógico, en seis módulos |
| Columnas | 426, todas con comentario en español; 524 comentarios en total entre tablas, vistas y columnas |
| Restricciones | 45 claves primarias, 100 claves foráneas, 39 únicas, 137 CHECK |
| Índices | 143, de los cuales 8 son únicos parciales |
| Triggers | 68 |
| Funciones | 16, todas con `search_path` fijo |
| Vistas | 6 |
| Migraciones | 12 |
| Cargas iniciales | 4 de referencia operativa y 1 de desarrollo, todas reproducibles |
| Pruebas | 6 archivos SQL y una prueba de concurrencia |

Las seis vistas son `v_detalle_version_vigente`, `v_reserva_pendiente`, `v_ejecucion_insumo_consumo`, `v_orden_saldo`, `v_conciliacion_inventario` y `v_historial_visible`.

### Identificadores (G-1)

- **`id uuid`** (`gen_random_uuid()`) es la clave de todas las relaciones.
- **`codigo text unique`** guarda el identificador público actual:
  - OR-000001, por la secuencia `orden_numero_seq`;
  - DET-001, único dentro de su Orden;
  - MOD-0001;
  - los códigos de catálogo;
  - los IDs que usa hoy la API.
- **Excepciones:**
  - las tablas de relación usan la clave compuesta de sus referencias;
  - `recepcion` y `salida` usan `orden_id`;
  - `empresa` tiene una sola fila.

### Tipos

| Dato | Tipo |
|---|---|
| Importes en pesos | `numeric(14,2)` |
| Cantidades | `numeric(12,3)` |
| Fechas | `timestamptz` |
| Estados y tipos | `text` con `CHECK` |
| Copias cerradas (documentos, versiones de recepción, textos legales, datos de eventos) | `jsonb` |
| Listas | `text[]` |

### Inmutabilidad

| Clase | Tablas | Mecanismo |
|---|---|---|
| Inmutables | Eventos, libro de inventario, versiones, decisiones, controles, ajustes, check-in, salida, fotos, notas, versiones de recepción, override, declarado de Ejecución, devoluciones, recálculos de descuentos, documentos, textos legales, auditoría | Trigger que rechaza UPDATE y DELETE para cualquier usuario, más permisos del backend de solo SELECT e INSERT |
| Se completan una vez | `accion_usuario` (respuesta y Orden), `pago` (anulación), `descuento` (reversión, DEC-AJ-10), `documento_cliente` (cierre de vigencia), `ejecucion` (mientras está en curso), `recepcion` (hasta decidir la custodia) | Triggers específicos y permisos por columna |
| Estado actual | `orden`, `detalle`, `toma`, `cliente`, `equipo`, catálogos | UPDATE permitido; DELETE prohibido. Una Orden cerrada no cambia, salvo su contador de eventos |
| Saldos de insumo | `stock_fisico`, `stock_reservado` | Solo los cambia el trigger del libro; el backend no tiene permiso de UPDATE sobre esas columnas |

---

## 2. Tablas y relaciones

«comp.» indica una clave foránea compuesta que valida que el registro relacionado pertenezca a la misma Orden o al mismo Detalle.

| Módulo | Tabla | Referencias principales | Restricciones destacadas |
|---|---|---|---|
| M1 | `cliente` | `usuario` | Física o jurídica; sin borrado |
| M1 | `documento_cliente` | `cliente`, `tipo_documento` (comp. con exige_unicidad), sí misma | Uno vigente por Cliente y tipo; número vigente único entre Clientes; solo se cierra la vigencia |
| M1 | `modelo_equipo` | — | MOD-nnnn generado por `siguiente_codigo('MOD')` y fijo; marca, modelo y variante únicos (DEC-AJ-12) |
| M6 | `precio_tipo_modelo` | `tipo_reparacion`, `modelo_equipo` | Única por par; `precio >= 0`; sin borrado: un precio retirado queda inactivo (DEC-AJ-12) |
| M6 | `variante_reparacion` | — | Código estable (APPLE, APPLE_EXPRESS, MULTIMARCA); nombre único; alcance de marca APPLE u OTRAS_MARCAS; sin borrado (DEC-AJ-31) |
| M6 | `clase_reparacion` | — | Tipo de Reparación de nivel 1; CR-nnn por `siguiente_codigo('CR')` y fijo; nombre único; sin borrado. Sus variantes son filas de `tipo_reparacion` con `clase_reparacion_id` y `variante_reparacion_id`, únicas por par (DEC-AJ-31) |
| M6 | `compatibilidad_reparacion` | `tipo_reparacion`, `modelo_equipo` | Tipo + Variante + Modelo, única por par; tipo, modelo y origen fijos; se desactiva; solo se borra con un Tipo eliminado sin historial (DEC-AJ-32) |
| M6 | `carga_catalogo_reparaciones` | `usuario` | Inmutable; huella SHA-256 de los archivos y resumen (DEC-AJ-33) |
| M1 | `equivalencia_modelo` | `modelo_equipo`, `usuario`, sí misma | Producto de origen (`tp_id`) → modelo técnico; una vigente por fuente y producto (índice único parcial); versiones inmutables (trigger), corrección por reemplazo; APROBADA si y solo si tiene modelo (DEC-AJ-36) |
| M6 | `importacion_precio` | `usuario` | Inmutable; formato XLSX, CSV o TEXTO; al menos un precio nuevo o actualizado; sus cambios están en `cambio_configuracion.importacion_id` (DEC-AJ-13) |
| M1 | `equipo` | `modelo_equipo` | Capacidad en GB más el texto original |
| M2 | `orden` | `cliente`, `equipo`, `modelo_equipo`, sí misma | Cliente según el origen; garantía con Orden de origen; cerrada no cambia |
| M2 | `orden_detalle_origen` | `orden` (comp.), `detalle` (comp.) | El Detalle reclamado es de la Orden de origen |
| M2 | `recepcion`, `recepcion_version`, `recepcion_nota` | `orden`, `usuario` | Una sola decisión de custodia; decidida no cambia |
| M2 | `checkin`, `salida`, `foto` | `orden`, `usuario` | Inmutables; una salida por Orden; hasta 10 fotos |
| M2 | `detalle` | `orden`, sí mismo, `usuario` | Código por Orden; cancelación y control completos |
| M2 | `detalle_version` | `detalle`, `tipo_reparacion`, sí misma (comp.), `modelo_equipo`, `usuario` | Número único por Detalle; inmutable; copia del trabajo y origen del precio (DEC-AJ-12): MANUAL exige motivo, quién y cuándo; PENDIENTE vale 0 |
| M2 | `decision_cliente`, `ajuste_garantia` | `detalle_version` o `detalle`, `usuario` | Inmutables |
| M2 | `toma` | `orden`, `usuario`, `mesa_trabajo` | Una ACTIVA por Orden |
| M2 | `ejecucion` | `detalle`, `detalle_version` y `toma` (comp.) | Una EN_PROGRESO por Orden; terminada no cambia |
| M2 | `ejecucion_insumo`, `control_tecnico` | `ejecucion` (comp.), `insumo`, `detalle` | Solo lo declarado; inmutables |
| M2 | `evaluacion_tecnica` | `detalle`, `usuario` | Posición única por Detalle; motivo salvo CONFIRMADO; inmutable (macroiteración V1.4) |
| M5 | `cambio_configuracion` | `usuario`, `importacion_precio` | Inmutable; vista `historial_precio` (macroiteración V1.4); `importacion_id` solo en PRECIO_MODELO (DEC-AJ-13) |
| M5 | `permiso` | — | Roles que habilitan cada permiso configurable; sin fila rige el predeterminado (DEC-MI-12, `20261113000100`) |
| M2 | `reclamo_garantia` | `orden`, `usuario` | Inmutable salvo su continuación, una sola vez (DEC-MI-02, `20261113000400`) |
| M6 | `motivo_operativo`, `parametro` | — | Motivos de cancelación e interrupción y parámetros operativos; no se borran (DEC-MI-13/14/15, `20261113000500`) |
| M2 | `seguimiento_retiro` | `orden`, `usuario` | Posición única por Orden; inmutable (DEC-MI-14) |
| M6 | `plantilla_mensaje` | — | Plantillas de WhatsApp; no se borran (DEC-MI-08, `20261113000600`) |
| M2 | `comunicacion_cliente`, `comunicacion_confirmacion` | `orden`, `usuario`, `comunicacion_cliente` | Intento inmutable; una confirmación por intento, inmutable; nunca entregado ni leído (DEC-MI-08) |
| M1 | `consentimiento_comunicacion` | `cliente`, `usuario` | Historial inmutable por finalidad y canal (DEC-MI-08) |
| M4 | `firma_documento` | `documento_emitido`, `usuario` | Inmutable; fuera de la Orden, admite la Orden cerrada (DEC-MI-06, `20261113000700`) |
| M2 | `correccion_vinculo_equipo` | `orden`, `usuario` | Posición única por Orden; inmutable; códigos de Equipo como texto (DEC-MI-11, `20261113000800`) |
| M3 | `lote_insumo` | `insumo`, `usuario` | Número único por insumo; inmutable; el saldo sale del libro (`v_saldo_lote`) (DEC-MI-10, `20261113000900`) |
| M3 | `proveedor`, `solicitud_compra`, `orden_compra`, `orden_compra_item`, `recepcion_compra`, `recepcion_compra_linea` | `insumo`, `usuario`, entre sí | Recepción ≤ pedido (trigger con bloqueo de la orden); remito único por orden; confirmada o cancelada una vez; líneas inmutables (DEC-MI-09, `20261113001000`) |
| M6 | `tipo_equipo`, `checklist_pregunta` | entre sí | Sin borrado; al menos dos opciones por pregunta (DC12, `20261113001100`). `tipo_equipo` es la copia de solo lectura del catálogo de Ventas: código de Ventas tal cual, columna de origen y última sincronización (DEC-MI-16, `20261115000100`) |
| M2 | `checklist_registro`, `informacion_faltante_confirmacion` | `orden`, `usuario` | Posición única por Orden; motivo desde la segunda versión; inmutables (DC12) |
| M3 | `insumo` | `categoria_insumo`, `fabricante_repuesto` | `stock_fisico >= stock_reservado >= 0`; nace en cero; `stock_minimo` opcional y `>= 0` (DEC-AJ-11, `20261124000200`); clasificación opcional: categoría (el nivel más específico), fabricante, variante y código del fabricante (DEC-AJ-14, `20261124000500`) |
| M3 | `categoria_insumo` | sí misma | CAT-nnn fijo; dos niveles (el padre es una categoría sin padre y no cambia, por trigger); nombre único entre pares sin distinguir mayúsculas; sin borrado (DEC-AJ-14) |
| M3 | `fabricante_repuesto` | — | FAB-nnn fijo; nombre único sin distinguir mayúsculas; sin borrado (DEC-AJ-14) |
| M3 | `insumo_compatibilidad` | `insumo`, `modelo_equipo` | Clave (insumo, modelo); sin filas: universal; el conjunto se reemplaza (el backend borra e inserta) y cada cambio se audita en `cambio_configuracion` (DEC-AJ-14) |
| M3 | `tipo_reparacion_requisito` | `tipo_reparacion`, `categoria_insumo` | Uno por (tipo, categoría); tipo y categoría fijos (trigger); sin borrado: retirado, inactivo; `rma_backend` actualiza `cantidad`, `posicion` y `activo` (DEC-AJ-14, `20261124000600`) |
| M2 | `detalle_pieza` | `detalle`, `tipo_reparacion_requisito` (comp. con el tipo), `categoria_insumo`, `insumo`, `modelo_equipo`, `usuario`, sí misma (comp. con el Detalle) | Append-only e inmutable; cada registro reemplaza al último del mismo requisito (cadena lineal, trigger); copia la categoría del requisito; con pieza, un insumo vigente; sin pieza solo CAMBIO_MODELO o REDEFINICION; SUSTITUCION y compatibilidad no verificada con motivo (DEC-AJ-14) |
| M3 | `movimiento_inventario` | `insumo`, `orden`, `detalle` y `ejecucion` (comp.), sí mismo (comp.), `motivo_ajuste`, `usuario`, `accion_usuario` | Vínculos por tipo; DESPERDICIO y DEVOLUCION sin operación; inmutable; sin ON CONFLICT |
| M3 | `override_recursos`, `override_insumo` | `detalle_version` (comp.), `insumo` | Vale para una versión; cálculo del impacto verificado |
| M4 | `pago`, `devolucion_dinero` | `orden`, `medio_pago`, `usuario` | Solo cliente externo; importe fijo; anulación única; devolución sin superar el pago |
| M4 | `descuento` | `orden`, `usuario`, `detalle`, sí mismo (`corrige_a`) | Porcentaje hasta 100; inmutable salvo la reversión, una vez y con la Orden abierta (DEC-AJ-10) |
| M4 | `descuento_recalculo` | `descuento` (comp. con `orden`), `detalle`, `usuario` | Inmutable; solo con la Orden abierta (DEC-AJ-10) |
| M4 | `documento_emitido` | `orden`, `texto_legal`, sí mismo (comp.) | Orden, tipo y versión únicos; versión nueva con motivo |
| M5 | `accion_usuario` | `usuario`, `orden` | Clave de idempotencia única entre las confirmadas |
| M5 | `evento_negocio` | `accion_usuario` (comp. con CONFIRMADA), `orden`, `tipo_evento` y otras | Secuencia única por Orden, asignada por la base; inmutable |
| M5 | `tipo_evento`, `equivalencia_historial`, `auditoria_tecnica` | `tipo_evento`, `usuario` | 51 tipos de negocio y 1 técnico; 84 equivalencias |
| M6 | `usuario`, `rol`, `usuario_rol` | — | Email único; cuatro roles |
| M6 | `mesa_trabajo`, `mesa_tipo_reparacion`, `tipo_reparacion`, `tipo_reparacion_insumo`, `medio_pago`, `tipo_documento`, `motivo_ajuste`, `empresa`, `texto_legal` | — | Sin borrado; texto legal inmutable |

**Ciclos:** no hay ciclos de claves foráneas entre tablas distintas (prueba `10_esquema.sql`).

**Claves foráneas sin índice propio (48):** apuntan a usuarios, catálogos o registros que nunca se borran ni se consultan en sentido inverso, como `registrado_por`, `medio_pago_id` o `texto_legal_id`. No se indexan sin evidencia de uso; el asesor de rendimiento de Supabase las va a informar.

**Orden de creación:**
1. M6 configuración;
2. M3 insumos;
3. M5 base;
4. M1;
5. M2;
6. M3 libro y override;
7. M4;
8. M5 eventos;
9. vistas;
10. acceso;
11. datos de referencia.

---

## 3. Migraciones y datos iniciales

| Archivo | Contenido |
|---|---|
| `20261102000100_base.sql` | Esquema y funciones de inmutabilidad |
| `20261102000200_m6_usuarios_configuracion.sql` | Usuarios, roles y configuración |
| `20261102000300_m3_insumos.sql` | Insumos e insumos previstos |
| `20261102000400_m5_trazabilidad_base.sql` | Acciones, tipos de evento, equivalencias, auditoría |
| `20261102000500_m1_clientes_equipos.sql` | Clientes, documentos, modelos, equipos |
| `20261102000600_m2_ordenes_reparaciones.sql` | Órdenes y reparaciones |
| `20261102000700_m3_movimientos_override.sql` | Libro de inventario y override |
| `20261102000800_m4_finanzas_documentos.sql` | Pagos, devoluciones, descuentos, documentos |
| `20261102000900_m5_eventos.sql` | Eventos e historial visible |
| `20261102001000_vistas_conciliacion.sql` | Valores calculados e integridad |
| `20261102001100_acceso.sql` | Rol `rma_backend` y permisos |
| `20261102001200_datos_referencia.sql` | Roles, DNI, 52 tipos de evento, 84 equivalencias |

**Iteración funcional 1 (`20261111000100_it1_alineacion_v14.sql`, aditiva):** columnas que admiten vacío en `orden_detalle_origen` (días, vencimiento y vigencia evaluados en PROC-REP-036 y, si el Detalle estaba vencido, su excepción: usuario, fecha y motivo; DEC-IT1-03), `detalle` (solicitud de desistimiento: usuario, fecha, motivo y canal) y `ejecucion` (estado del trabajo y reversibilidad, solo si está INTERRUMPIDO); `descuento.clase` (DESCUENTO por defecto o CORTESIA, total o parcial); el tipo de evento EV-REP-052 «Excepción de garantía autorizada» (52 de negocio desde entonces) y tres equivalencias del historial (036 sin acción, 036 con la excepción y 046 con la solicitud de desistimiento).

**Macroiteración V1.4 (aditivas):**

- **`20261112000100_evaluacion_tecnica.sql`:** `detalle.origen_diagnostico`, que admite vacío (RECEPCION o REVISION_TECNICA; vacío en los Detalles anteriores); DESCARTE_TECNICO en `cancelacion_origen`; la tabla inmutable `evaluacion_tecnica`; equivalencias de 182, 183, 184 y 128.
- **`20261112000200_configuracion_auditada.sql`:** la tabla inmutable `cambio_configuracion`, con `secuencia` identity; la vista `historial_precio`; DELETE en `mesa_tipo_reparacion` para `rma_backend`.
- **`20261120000100_codigos_automaticos.sql`** (Configuración v2, CFG-01): una secuencia por prefijo (`codigo_tr_seq` … `codigo_rga_seq`) y `rma.siguiente_codigo(prefijo)`, que formatea sin truncar y saltea los códigos usados sin distinguir mayúsculas (puede dejar huecos); trigger `impedir_cambio_codigo` en seis catálogos; índices únicos `upper(codigo)` en `tipo_reparacion` e `insumo` (`clave` y `codigo`). Sin tablas nuevas.
- **`20261120000200_permisos_operativos.sql`** (CFG-03): copia la fila de `COMPRAS_GESTIONAR` de `rma.permiso`, si existe, a los cinco permisos de Compras, con auditoría; no borra la fila anterior.

**Ajustes funcionales, iteración 2 (rama `feat/ajustes-funcionales-uat`, aditiva, solo local):**

- **`20261124000100_ajuste_comercial_reversion.sql`** (DEC-AJ-10, bloque 5): en `descuento`, `codigo`, la evidencia (`precio_original`, `importe_aplicado`, `precio_final`), `corrige_a` y la reversión (`revertido_por`, `revertido_en`, `reversion_motivo`, todo o nada); todas admiten vacío. `descuento_validar()` reemplaza a `descuento_inmutable`: solo completa la reversión, una vez y con la Orden abierta, y `rma_backend` solo puede actualizar esas tres columnas. Una corrección apunta a un registro revertido del mismo destino. Tabla inmutable `descuento_recalculo`. `v_orden_saldo` con las mismas columnas, sin los revertidos. Equivalencia ACC-REP-072 → EV-REP-041, visible en el historial. Queda en 73 tablas y 8 vistas. Detalle: [`../ajustes-funcionales-discovery.md`](../ajustes-funcionales-discovery.md), sección 11.2.
- **`20261124000200_stock_minimo.sql`** (DEC-AJ-11, bloque 6): `insumo.stock_minimo numeric(12,3)`, opcional (vacío: sin mínimo) y `>= 0` (`insumo_stock_minimo_no_negativo`), con comentario; `rma_backend` puede actualizarla (sigue sin poder escribir los saldos). El CHECK `solicitud_compra_origen_check` se reemplaza para admitir `STOCK_MINIMO` además de `MANUAL` y `FALTANTE`. Ningún dato cambia; sin tablas nuevas: sigue en 73 tablas y 8 vistas. Detalle: [`../ajustes-funcionales-discovery.md`](../ajustes-funcionales-discovery.md), sección 11.3.
- **`20261124000300_precio_por_modelo.sql`** (DEC-AJ-12, bloque 7): `tipo_reparacion.precio_por_modelo` (falso en los existentes); tabla `precio_tipo_modelo` (única por par, sin borrado, `rma_backend` inserta y actualiza `precio` y `activo`); secuencia `codigo_mod_seq` y el prefijo `MOD` en `siguiente_codigo`, con el código de `modelo_equipo` fijo; en `detalle_version`, `nombre_trabajo`, `modelo_equipo_id`, `origen_precio`, `precio_motivo`, `precio_definido_por`, `precio_definido_en` y `solo_precio`, con sus CHECK; entidades `MODELO_EQUIPO` y `PRECIO_MODELO` en `cambio_configuracion`; `historial_precio` con la columna `modelo_equipo`; equivalencia ACC-REP-083 → EV-REP-026. Ningún dato cambia. Queda en 74 tablas y 8 vistas. Detalle: [`../ajustes-funcionales-discovery.md`](../ajustes-funcionales-discovery.md), sección 11.4.
- **`20261124000400_importacion_precios.sql`** (DEC-AJ-13, bloque 7): tabla inmutable `importacion_precio` (quién, cuándo, formato, nombre del archivo y cuántos precios nuevos, actualizados y sin cambios; `rma_backend` solo inserta y lee); `cambio_configuracion.importacion_id` (FK, vacío en lo existente, CHECK `cambio_configuracion_importacion_precio`: solo en PRECIO_MODELO) con su índice parcial; `historial_precio` con la columna `importacion_id` al final. Ningún dato cambia. Queda en 75 tablas y 8 vistas. Detalle: [`../ajustes-funcionales-discovery.md`](../ajustes-funcionales-discovery.md), sección 11.5.
- **`20261124000500_clasificacion_insumos.sql`** (DEC-AJ-14, bloque 8, parte A): tablas `categoria_insumo` (dos niveles por el trigger `categoria_insumo_dos_niveles`, nombre único entre pares, código fijo, sin borrado; `rma_backend` inserta y actualiza `nombre` y `activo`), `fabricante_repuesto` (ídem) e `insumo_compatibilidad` (`rma_backend` lee, inserta y borra: es un conjunto auditado); en `insumo`, `categoria_id`, `fabricante_id`, `variante` y `codigo_fabricante`, opcionales, con `grant update`; secuencias `codigo_cat_seq` y `codigo_fab_seq` y los prefijos `CAT` y `FAB` en `siguiente_codigo`; entidades `CATEGORIA_INSUMO` y `FABRICANTE_REPUESTO` en `cambio_configuracion`. Ningún dato cambia ni hay movimientos de stock. Queda en 78 tablas y 8 vistas. Detalle: [`../ajustes-funcionales-discovery.md`](../ajustes-funcionales-discovery.md), sección 11.6.

- **`20261124000600_requisitos_pieza.sql`** (DEC-AJ-14, bloque 8, parte B): tablas `tipo_reparacion_requisito` (requisito por categoría o subcategoría y cantidad, junto a `tipo_reparacion_insumo`) y `detalle_pieza` (la pieza elegida de cada requisito de un Detalle, append-only); `rma_backend` actualiza `cantidad` y borra en `tipo_reparacion_insumo` (los previstos concretos se editan desde Configuración, auditados); equivalencias ACC-REP-084 → EV-REP-010 y, la sustitución de una pieza reservada, → EV-REP-024. El libro no cambia: la pieza se reserva, se libera y se consume con los movimientos de siempre. Ningún dato cambia. Queda en 80 tablas y 8 vistas. Detalle: [`../ajustes-funcionales-discovery.md`](../ajustes-funcionales-discovery.md), sección 11.7.
- **`20261127000100_catalogo_reparaciones.sql`** (DEC-AJ-31 a 33): tablas `variante_reparacion`, `clase_reparacion` (secuencia `codigo_cr_seq` y prefijo `CR` en `siguiente_codigo`, código fijo), `compatibilidad_reparacion` (tipo, modelo y origen fijos por trigger; `rma_backend` inserta, actualiza `activo` y borra solo al eliminar un Tipo sin historial) y `carga_catalogo_reparaciones` (inmutable); en `tipo_reparacion`, `clase_reparacion_id` y `variante_reparacion_id` (juntas, únicas por par, nunca en TR-OTROS); entidades `CLASE_REPARACION`, `VARIANTE_REPARACION` y `COMPATIBILIDAD_REPARACION` en `cambio_configuracion`. Ningún dato cambia. Queda en 84 tablas. Detalle: [`../catalogo-reparaciones.md`](../catalogo-reparaciones.md).
- **`20261128000100_equivalencia_modelo.sql`** (DEC-AJ-36): tabla `equivalencia_modelo` (versionada; `rma_backend` lee, inserta y solo actualiza `vigente`) y la entidad `EQUIVALENCIA_MODELO` en `cambio_configuracion`. Ningún dato cambia. Queda en 85 tablas. Detalle: [`../catalogo-modelos-maestro.md`](../catalogo-modelos-maestro.md), sección 10.

**Macroiteración integral (rama `feat/macro-integral`, aditivas, aplicadas solo en la base local; ninguna en Supabase):**

- **`20261113000100_roles_permisos.sql`:** tabla `permiso` (roles configurados por permiso) y más entidades admitidas en `cambio_configuracion` (DEC-MI-12).
- **`20261113000200_ajuste_por_detalle.sql`:** `descuento.detalle_id` y `v_orden_saldo` recalculada con el ajuste por Detalle (DEC-MI-03).
- **`20261113000300_politica_garantia.sql`:** plazos con y sin check-in y política RMA por Tipo; motivo del check-in; copia en el Detalle (DEC-MI-01, 05).
- **`20261113000400_reclamos_garantia.sql`:** tabla `reclamo_garantia` y la equivalencia ACC-REP-MI02 → EV-REP-001 (DEC-MI-02).
- **`20261113000500_motivos_parametros_retiro.sql`:** `motivo_operativo`, `parametro` (PLAZO_RETIRO_DIAS = 30) y `seguimiento_retiro` (DEC-MI-13/14/15).
- **`20261113000600_comunicaciones.sql`:** `plantilla_mensaje` (cinco iniciales), `comunicacion_cliente`, `comunicacion_confirmacion` y `consentimiento_comunicacion` (DEC-MI-08).
- **`20261113000700_firmas_documentos.sql`:** `firma_documento` (DEC-MI-06).
- **`20261113000800_identidad_equipo.sql`:** `correccion_vinculo_equipo` y el comentario de `equipo` (DEC-MI-11).
- **`20261113000900_lotes_inventario.sql`:** `insumo.control` (SIN_LOTE por defecto: el stock existente no cambia) y `insumo.precio`; `lote_insumo`; `movimiento_inventario.lote_id`; desperdicio y lote en `ejecucion_insumo` (`cantidad_utilizada` sigue siendo todo lo que salió, utilizado más desperdicio y mayor que cero, con `desperdicio <= cantidad_utilizada`: la versión anterior lee cualquier fila; `v_ejecucion_insumo_consumo` declara solo lo utilizado); la vista `v_saldo_lote`; DESPERDICIO y DEVOLUCION habilitados; el trigger del libro valida lotes y el stock sin lote identificado, y `verificar_integridad()` suma LOTE_NEGATIVO y SIN_LOTE_NEGATIVO (DEC-MI-10).
- **`20261113001000_compras.sql`:** `proveedor`, `solicitud_compra`, `orden_compra`, `orden_compra_item`, `recepcion_compra`, `recepcion_compra_linea`; triggers que impiden recibir más de lo pedido (aun en paralelo) y cambiar lo confirmado (DEC-MI-09).
- **`20261113001100_checklist_recepcion.sql`:** `tipo_equipo`, `checklist_pregunta`, `checklist_registro`, `informacion_faltante_confirmacion` (DC12).
- **`20261115000100_tipo_equipo_catalogo_ventas.sql`:** `tipo_equipo` pasa a ser la copia del catálogo de Ventas (DEC-MI-16): `campo_origen` y `sincronizado_en` (admiten vacío) y la restricción del código ampliada (todo `TEQ-...` sigue siendo válido). Sin tablas nuevas.
- **`20261116000100_recargos_medio_pago.sql`** (iteración de UX de Recepción, DEC-UX-08; solo local, sin aplicar en Supabase): `medio_pago.recargo_porcentaje numeric(5,2)` (0 a 100, Transferencia 2) y, en `pago`, `recargo_porcentaje numeric(5,2)` y `recargo_importe numeric(14,2)`, con valor 0 en los pagos existentes y control de rango. `pago_validar()` suma las dos columnas a lo que no cambia después del alta (y `rma_backend` sigue sin poder actualizarlas). El CHECK de `cambio_configuracion.entidad` admite `MEDIO_PAGO`. Sin tablas nuevas: el esquema sigue en 69 tablas y 8 vistas. Transferencia queda en 2 % en cualquier base porque los medios ya los carga `e4_agregado`; la carga de referencia no toca el recargo de un medio existente.
- **`20261116000200_recargo_detalles_devoluciones.sql`** (DEC-UX-13, DEC-UX-14 y DEC-UX-03; solo local, sin aplicar en Supabase): `pago.recargo_distribucion jsonb` (lista `[{detalle_id, importe}]`, vacía por defecto) e inmutable en `pago_validar()`; `devolucion_dinero.recargo_importe numeric(14,2)` (0 por defecto, no negativo) con el tope «recargo devuelto ≤ recargo del pago» en `devolucion_dinero_validar()`; `recepcion.observaciones_unificadas boolean` (false por defecto). Sin tablas nuevas: sigue en 69 tablas y 8 vistas.

- **`20261117000100_copias_origen_externo.sql`** (bloque C, entrega 1; solo local, sin aplicar en Supabase). Diseño en [`../persistencia-catalogos.md`](../persistencia-catalogos.md).
  - **`sincronizacion_origen`:** el registro de intentos.
    - Nace `EN_CURSO` con la hora de la base y una reserva de una hora como máximo, aunque el `insert` traiga otra cosa.
    - Termina una sola vez, con la hora de la base: EXITOSA, FALLIDA, RECHAZADA o INTERRUMPIDA (esta última solo si la reserva venció).
    - No se borra.
    - El índice único parcial `sincronizacion_origen_en_curso` admite **una sola sincronización en curso por copia** entre todas las instancias.
    - `reservar_sincronizacion()` da por interrumpida una reserva vencida y crea la nueva con la hora de la base.
  - **`catalogo_producto`:** la copia del catálogo de Ventas.
    - Solo se escribe dentro de una sincronización `EN_CURSO` de su copia, con `FOR SHARE` sobre el intento. Así, una aplicación tardía de una reserva interrumpida se rechaza.
    - No se borra.
    - El identificador y la primera sincronización no cambian.
  - **Permisos de `rma_backend`:**
    - lee e inserta en las dos tablas, sin `delete` ni `truncate`;
    - del intento, actualiza solo el resultado, el mensaje y los contadores (el fin lo fija la base);
    - de la copia, actualiza todo menos su identidad y su primera sincronización;
    - ejecuta `reservar_sincronizacion()`; las funciones trigger no son ejecutables por `PUBLIC`.
  - **Clasificación:** maestras en `01_reiniciar.sql` y `06_limpiar_e2e.sql`.
- **`20261117000200_propietario_sincronizacion.sql`** (bloque C, QA C1 M3; solo local). Solo el propietario de una reserva escribe la copia y finaliza el intento:
  - `sincronizacion_origen.propietario_hash` guarda el SHA-256 del secreto que entrega la reserva;
  - `propietario` es una columna transitoria en las dos tablas: la sentencia trae el secreto, el trigger lo verifica (`rma.hash_propietario`, STABLE) y lo vacía, y un `CHECK (propietario is null)` asegura que nunca se guarda;
  - `rma.reservar_sincronizacion(…, p_propietario)` reemplaza a la de 6 parámetros;
  - `rma_backend` suma `update (propietario)` en las dos tablas, y del intento actualiza solo el resultado, el mensaje, los contadores y esa columna transitoria;
  - dar por INTERRUMPIDA una reserva vencida no exige el secreto y vacía sus contadores.
  - **Compatibilidad:** sin clave foránea desde `orden.equipo_tipo_producto_id`. No cambia ninguna tabla existente; el backend publicado no las usa.

Con ellas el esquema `rma` tiene 71 tablas y 8 vistas (`tests/postgres/test_base_local.py`, `supabase/tests/10_esquema.sql`).

- **`20261119000100_productos_rt.sql`** (Reparación RT, etapa 1; solo local, sin aplicar en Supabase). Diseño en [`../reparacion-rt-discovery.md`](../reparacion-rt-discovery.md), secciones 6.2 y 10.
  - **`sincronizacion_origen`:** la restricción de `copia` pasa a llamarse `sincronizacion_origen_copia` y admite `PRODUCTOS_RT` además de `CATALOGO_VENTAS`. El registro, la reserva y el propietario no cambian.
  - **`producto_rt`:** la copia de consulta. Solo las columnas de la lista permitida (nunca `producto_passcode`, precios ni datos de personas), los datos del TipoProducto, los indicadores de la sincronización (`en_reparacion`, `presente_en_origen`, `eliminado_en_origen`, `conflicto_origen`, `cambio_identidad`, `imei_valido`, `imei_repetido`), `texto_busqueda` y `huella`.
    - Se escribe solo dentro de una sincronización `EN_CURSO` de `PRODUCTOS_RT` y con el secreto de su propietario (`producto_rt_validar`, como `catalogo_producto_validar`); `propietario` es transitoria.
    - No se borra; el identificador, la primera vez que se vio y el alta no cambian.
    - Controles: período de reparación coherente, IMEI válido = 15 dígitos, IMEI repetido solo si es válido, verificador solo si es válido.
    - Índices: el listado por defecto (parcial), el IMEI válido y no repetido (parcial) y el intento.
  - **Permisos de `rma_backend`:** lee e inserta, sin `delete`; actualiza todo menos el identificador, la primera vez que se vio y el alta.
  - **Clasificación:** maestra en `01_reiniciar.sql`, `03_verificar.sql` y `06_limpiar_e2e.sql`.
  - **Compatibilidad:** sin cambios en `orden` ni `equipo`; el backend publicado solo usa `CATALOGO_VENTAS` (ensayado con `ensayar_reparacion_rt.py`).

Con ella el esquema `rma` tiene 72 tablas y 8 vistas.

**`20261216000100_req015_garantia_orden.sql`** (Entrega 4, REQ015 y REQ007.3; DEC-AJ-93 y 94). Sin commit ni aplicar en ningún entorno remoto. Aditiva e idempotente:
- **`rma.orden`:** `modelo_garantia text not null default 'POR_DETALLE'` (`POR_DETALLE` o `POR_ORDEN`; el trigger `orden_modelo_garantia_fijo` impide cambiarlo), y `garantia_dias_ok`, `garantia_dias_no_ok`, `garantia_dias_sugeridos`, `garantia_dias` (enteros nulos, 0 a 730) y `garantia_vence_referencia` (fecha nula, la de la garantía original en una Garantía RMA). `orden_garantia_por_detalle_check`: una Orden `POR_DETALLE` tiene las cinco nulas. `orden_garantia_por_orden_check`: una Orden `POR_ORDEN` siempre tiene `garantia_dias_ok` y `garantia_dias_no_ok`.
- **`rma.checkin.resultado`:** nulo, o `OK`, `FALLA` o `NO_COMPROBABLE`, con `realizado = (resultado = 'OK')`. Los registros anteriores quedan nulos y conservan su significado.
- **`rma.ajuste_garantia_orden`** (nueva): `orden_id`, `dias_anteriores` (nulo si estaba a definir), `dias_nuevos` (0 a 730), `motivo` (no vacío), `usuario_id`, `registrado_en`, `posicion` (única por Orden). Inalterable (`impedir_modificacion`) y solo con la Orden abierta (`exigir_orden_abierta`). Sin acceso para `anon`, `authenticated` ni `service_role`; `select, insert` para `rma_backend`.
- **Parámetros:** `GARANTIA_CHECKIN_OK_DIAS` = `90` y `GARANTIA_CHECKIN_NO_OK_DIAS` = `30`, con `on conflict do nothing`.
- **Sin cambios** de permisos, Términos, documentos emitidos ni datos de las Órdenes existentes.
- **Compatibilidad:** el backend anterior inserta Órdenes `POR_DETALLE` y check-in sin resultado. Las Órdenes `POR_ORDEN` guardan en cada `rma.detalle` la copia del plazo (`garantia_dias`, `garantia_con_checkin`, `garantia_sin_checkin` y `politica_garantia_rma`), para que una vuelta atrás calcule lo mismo.
- **Pruebas:** `app/backend/tests/postgres/test_garantia_orden_postgres.py`.

Con ella el esquema `rma` tiene una tabla más.

**`20261217000100_p50_precio_pendiente.sql`** (P-50, REQ007.6; DEC-AJ-96). Aprobada por el PO el 17/12/2026; aplicada solo en PostgreSQL local, no en la UAT ni en producción. Idempotente, sin tablas ni columnas nuevas y sin cambiar datos:
- **Por qué hace falta:** el precio indefinido se sigue guardando como siempre (`origen_precio = 'PENDIENTE'` con `precio = 0`, que exige el `CHECK` de `detalle_version`). Pero la vista de conciliación `v_orden_saldo` informaba `PAGADO` cuando el saldo daba 0, aunque faltaran precios. El backend ya no lo hace, así que la vista y la aplicación daban estados distintos.
- **`v_orden_saldo`:**
  - Aplica la regla de `OrdenReparacion.estado_pago`. En Cliente Externo, si algún trabajo no cancelado tiene en su versión vigente el precio pendiente, un saldo 0 es parcial: la Orden queda `PARCIAL` si hubo pagos y `PENDIENTE` si no.
  - Las columnas, su orden y sus tipos no cambian. El backend desplegado (`3dba549`) no consulta esta vista: solo la usan las pruebas y las consultas de conciliación.
  - `create or replace view` conserva el dueño, los permisos (el `SELECT` de `rma_backend`, que viene del `GRANT` general del esquema) y los comentarios.
  - Sin precios pendientes, el resultado es el mismo de antes.
- **Comentarios:** el de `detalle_version.origen_precio` deja de decir que un precio pendiente bloquea el comprobante de ingreso; el de `v_orden_saldo.estado_pago` explica el saldo parcial.
- **Vuelta atrás:** ejecutar el bloque `create or replace view rma.v_orden_saldo` de `20261124000100_ajuste_comercial_reversion.sql`. No toca datos ni permisos.
- **Respaldos:** el respaldo lleva solo datos (`--data-only`) y la vista no tiene datos. `restaurar.sh` exige que el destino tenga las mismas migraciones que el manifiesto: un respaldo previo a esta migración se restaura sobre una base sin ella, y uno posterior, con ella.
- **Sin cambios** de datos, permisos ni documentos emitidos.
- **Pruebas:** `app/backend/tests/postgres/test_p50_precio_pendiente_postgres.py`. Cubren la vista frente a la aplicación, la idempotencia, que la migración no cambia los datos, los comentarios y la firma de la vista (columnas, orden, tipos, dueño, permisos, opciones y comentarios iguales a la definición anterior), con la vuelta atrás y el `SELECT` de `rma_backend`.

Con ella quedan 74 migraciones; las tablas siguen siendo 92.

**`20261220000100_p50_autorizacion_automatica.sql`** (P-50, REQ007.6; DEC-AJ-98). Revisión del PO del 20/12/2026; **sin aplicar** en ninguna base remota. En el cierre conjunto con REQ023 se aplicó en PostgreSQL 17 local, con las pruebas de PostgreSQL. Idempotente, sin tablas ni columnas nuevas y sin cambiar datos:
- **Por qué hace falta:** en Cliente Externo todo trabajo con precio queda autorizado al definirse, también el del Taller. Esa autorización se registra en `rma.decision_cliente` con el origen nuevo `AUTOMATICA`. Los `CHECK` de la migración `20261125000100` solo admitían `DECISION_REGISTRADA` y `TRABAJO_DE_RECEPCION`, así que la primera autorización de ese tipo se rechazaría al guardar.
- **Cambios:**
  - `decision_cliente_origen_valido` admite `AUTOMATICA`;
  - `decision_cliente_canal_segun_origen` exige para `AUTOMATICA` lo mismo que para `TRABAJO_DE_RECEPCION`: sin canal y `AUTORIZADO`;
  - los comentarios de `canal` y `origen` describen el valor nuevo.
- **Datos:** no modifica ninguna fila (`decision_cliente` es inmutable). Las decisiones ya registradas conservan su origen.
- **Compatibilidad:** el backend anterior no escribe `AUTOMATICA`, pero tampoco lo lee: su modelo valida el origen. Después del corte, la vuelta atrás de DEC-AJ-98 es funcional, con el parámetro de la política desactivado ([`DESPLIEGUE_UAT.md`](../DESPLIEGUE_UAT.md), 35.3).
- **Vuelta atrás:** no se revierte. Volver a los `CHECK` anteriores fallaría si ya hay filas `AUTOMATICA`.
- **Pruebas pendientes (cierre técnico):** aplicar y reaplicar en local, guardar y releer una autorización `AUTOMATICA` en PostgreSQL, y comprobar que los `CHECK` rechazan `AUTOMATICA` con canal o con `RECHAZADO`.

Con ella quedarán 75 migraciones; las tablas siguen siendo 92.

**REQ023 (P-51, DEC-AJ-99): edición administrativa de Órdenes entregadas.** Autorización de implementación del PO del 20/12/2026. Tres migraciones aditivas, separadas a pedido del PO y **sin aplicar** en ninguna base remota. Probadas en PostgreSQL 17 local con `tests/postgres/test_req023_edicion_postgres.py`. No modifican filas ni permisos. Procedimiento y vuelta atrás: [`DESPLIEGUE_UAT.md`](../DESPLIEGUE_UAT.md), sección 36.

- **`20261221000100_req023_edicion_administrativa.sql` (M1, núcleo, auditoría y override):**
  - **`rma.edicion_administrativa`:** una fila por edición guardada, append-only (`impedir_modificacion`). Guarda la Orden, el usuario, el rol, el motivo (opcional, 16.3), la huella anterior y la nueva, y `cambios` y `referencias` en JSONB (16.12). `posicion` es única por Orden. `rma_backend` tiene `SELECT` e `INSERT`.
  - **`rma.override_vigente(orden)`:** verdadero solo si la transacción en curso registró una edición de esa Orden: la columna `transaccion xid8` (por omisión `pg_current_xact_id()`) coincide con `pg_current_xact_id()`. `registrada_en` guarda el instante del comando del dominio, independiente del control. No usa variables de sesión: el registro de consultas del backend prohíbe `set_config`.
  - **Guardas reemplazadas,** sin cambios cuando no hay override:
    - `exigir_orden_abierta`: lista blanca `recepcion_nota`, `checkin`, `detalle`, `pago`, `devolucion_dinero`, `descuento`, `descuento_recalculo` y `ajuste_garantia_orden`;
    - `orden_cerrada_no_cambia`: con override nunca cambian `codigo`, `origen`, `estado_workflow`, `posicion_proceso`, `cerrada_en`, `creada_en` ni `orden_origen_id`;
    - `descuento_validar`: la reversión de un ajuste de una Orden cerrada, solo con override.
  - **Historial:** EV-REP-053 («Edición administrativa de una Orden entregada») y su equivalencia con ACC-REP-088.
- **`20261221000200_req023_correccion_entrega.sql` (M2, fecha efectiva):** `rma.correccion_entrega`, append-only. Guarda la fecha efectiva y los datos corregidos de quien retiró, enlazados a su edición de la misma Orden. Un trigger exige el override y la salida registrada. `rma.salida` no cambia (16.7).
- **`20261221000300_req023_trabajos_movimientos_correccion.sql` (M3, trabajos e inventario):**
  - `rma.detalle.registrado_por_correccion` (T-02), con FK a `edicion_administrativa.codigo`;
  - `detalle_cancelacion_origen_check` admite `CORRECCION_ADMINISTRATIVA` (T-03);
  - `movimiento_inventario` admite `CONSUMO_POR_CORRECCION` (I-03), sin Ejecución ni reserva y con usuario;
  - `aplicar_movimiento_inventario`: en una Orden cerrada solo admite `DEVOLUCION` y `CONSUMO_POR_CORRECCION` con override; una `DEVOLUCION` referencia un `CONSUMO` o un `CONSUMO_POR_CORRECCION` del mismo insumo, Orden y Detalle (P2-47, 24/12/2026), vuelve a su lote y no supera lo consumido; el consumo baja el físico y el disponible nunca queda negativo (16.8);
  - `v_saldo_lote` y `v_conciliacion_inventario` lo restan como un consumo.
- **Escritura del backend:** `storage/postgres/ordenes.py` inserta la edición **antes** de cualquier otra escritura y conserva `cerrada_en` (`coalesce`). La lectura (`ordenes_lectura.py`) reconstruye las ediciones, las correcciones y la marca de los Detalles. Los reportes usan la fecha efectiva (`coalesce` con la última corrección).

Con ellas quedarán 78 migraciones y 94 tablas.

**REQ024 y REQ025 (P-53 y P-54, DEC-AJ-100 y DEC-AJ-101): reunión del 22/12/2026.** Autorización de implementación del PO del 28/12/2026; cierre técnico del 29/12/2026 (sin reclasificaciones huérfanas y C-02). Dos migraciones aditivas, **sin aplicar fuera de PostgreSQL local**:

- **`20261228000100_req024_indicador_garantia.sql`:** `rma.orden.es_garantia boolean not null default false`. No completa datos: una Orden de Garantía RMA cuenta como garantía por su origen y el backend lo deriva (`indicador_garantia`). El filtro de reportes aplica `(o.es_garantia or o.origen = 'RMA_GARANTIA_REPARACION')`. Agrega también el evento EV-REP-055 y su equivalencia con ACC-REP-090 (C-02: actualización de los plazos de garantía de una Orden abierta), solo catálogo.
- **`20261228000200_req025_reclasificacion_orden.sql`:**
  - **`rma.reclasificacion_orden`:** una fila por Orden (`orden_id` único), inmutable (`impedir_modificacion`). Guarda el origen anterior (solo `RMA_GARANTIA_REPARACION`) y el nuevo (solo `CLIENTE_EXTERNO`), el usuario, el motivo opcional, los trabajos cancelados (JSONB), el indicador (siempre `false`: reclasificar lo desmarca, D4) y la transacción (`xid8`, por omisión `pg_current_xact_id()`). El trigger `reclasificacion_orden_validar` exige que la Orden sea hoy de Garantía RMA y esté abierta. El trigger de restricción diferido `reclasificacion_orden_sin_huerfanas` (`deferrable initially deferred`) comprueba al confirmar la transacción que la Orden quedó como Cliente Externo: una reclasificación sin el cambio de origen revierte la transacción. `rma_backend` solo tiene `select` e `insert`; `anon`, `authenticated` y `service_role` no tienen acceso. Las tres funciones trigger (`reclasificacion_orden_validar`, `reclasificacion_orden_sin_huerfanas` y `orden_origen_validar`) no se ejecutan desde PUBLIC ni desde los roles de la API (cierre del 30/12/2026).
  - **`orden_garantia_con_origen`** pasa a admitir una Orden de Cliente Externo con Orden de origen (la reclasificada).
  - **`rma.orden_origen_validar()`** (antes de insertar o de actualizar `origen` u `orden_origen_id`): rechaza un alta de Cliente Externo con Orden de origen, cualquier cambio de `orden_origen_id` y cualquier cambio de origen que no sea de Garantía RMA a Cliente Externo, con la Orden abierta y su fila de reclasificación en la misma transacción.
  - **Historial:** EV-REP-054 («Reclasificación de la Orden a cliente externo») y su equivalencia con ACC-REP-089.
- **Escritura del backend:** `storage/postgres/ordenes.py` inserta la reclasificación antes de actualizar la raíz, que sigue siendo la última escritura; sin una reclasificación nueva, el almacenamiento rechaza cualquier cambio de origen antes de llegar a la base.
- **Pruebas locales:** `tests/postgres/test_reunion_2212_postgres.py` (guardado y relectura del indicador, filtro de reportes, reclasificación en la misma fila, rechazo de los cambios directos, de una reclasificación huérfana y de modificar o borrar la reclasificación, C-02 con la regularización y EV-REP-055, privilegios de las funciones trigger, control de vuelta atrás a `00077-tuz` y reinicio, restauración y limpieza del UAT con una reclasificación), `tests/postgres/test_reunion_2212_equipos_rt_postgres.py` (indicador en el alta de Equipos RT), `supabase/tests/10_esquema.sql` y `test_base_local.py`.

Con ellas quedarán 80 migraciones y 95 tablas.

Las dos se aplicaron en São Paulo el 12/11/2026, con 23 migraciones y 47 tablas ([`ESTADO_PROYECTO.md`](../ESTADO_PROYECTO.md), sección B).

**Datos de referencia (en las migraciones):** iguales en todos los entornos.

**Datos operativos iniciales (`supabase/seeds/referencia_operativa/`), válidos para producción:**
- 5 medios de pago;
- empresa;
- Términos y Condiciones v1, con los 19 apartados copiados sin cambios de `terminosCondiciones.ts`;
- 36 modelos técnicos;
- 4 motivos de ajuste aprobados.

**Datos de desarrollo (`supabase/seeds/desarrollo/`):** ficticios; nunca se cargan en producción.

**Reproducibilidad:**
- Todas las cargas se pueden aplicar más de una vez: la segunda no cambia nada (probado).
- Las de catálogos usan `ON CONFLICT DO NOTHING`.
- El stock inicial de desarrollo inserta solo los ingresos que faltan, sin `ON CONFLICT`, que el libro no admite.

### Motivos de ajuste (aprobados el 02/11/2026)

| Código | Descripción | Operaciones permitidas |
|---|---|---|
| `RECUENTO` | Diferencia de recuento físico | Ajuste positivo y negativo |
| `ERROR_CARGA` | Corrección de un error de carga | Ajuste positivo y negativo |
| `DANIO` | Insumo dañado en el depósito | Solo ajuste negativo |
| `PERDIDA` | Insumo perdido o faltante | Solo ajuste negativo |

Los ingresos de stock no usan motivo de ajuste; llevan su motivo u origen en texto.

---

## 4. Restricciones implementadas en la base

**Inventario.**
- `CHECK (stock_reservado >= 0)` y `CHECK (stock_fisico >= stock_reservado)`.
- **El trigger `aplicar_movimiento_inventario`:**
  1. bloquea el insumo;
  2. rechaza un código repetido, también bajo `ON CONFLICT`;
  3. valida que consumos, liberaciones y desperdicios cierren una RESERVA del mismo insumo, Orden y Detalle sin superar lo pendiente, y que una devolución no supere lo consumido;
  4. valida el sentido del motivo;
  5. rechaza un disponible negativo;
  6. actualiza los saldos;
  7. guarda los saldos anterior y resultante.
- El insumo nace en cero.
- DESPERDICIO y DEVOLUCION están bloqueados por una restricción que se quita al habilitarlos.
- La conciliación con el libro está en `v_conciliacion_inventario` y `rma.verificar_integridad()`.

**Concurrencia.**
- Índices únicos parciales:
  - una toma ACTIVA por Orden;
  - una Ejecución EN_PROGRESO por Orden;
  - un documento vigente por Cliente y tipo;
  - un número de documento vigente único;
  - una clave de idempotencia confirmada.
- Bloqueos de fila:
  - el libro bloquea el insumo;
  - la secuencia de eventos y el límite de fotos bloquean la Orden;
  - la comprobación de Orden abierta toma un bloqueo compartido de la Orden, así que un cierre concurrente la espera.

**Eventos e idempotencia.**
- Clave foránea `(accion_id, accion_resultado)` hacia `accion_usuario (id, resultado)` con la constante `CONFIRMADA`: un evento no puede apuntar a una acción rechazada, y una transacción fallida no deja eventos.
- La secuencia por Orden la asigna la base.
- La clave de idempotencia es única por usuario entre las acciones confirmadas.
- La acción admite completar una vez su respuesta y su Orden.

**Documentos.**
- `texto_legal` es inmutable, con versión.
- `documento_emitido` guarda el contenido, el texto legal, la plantilla y, previstos, el PDF y su huella.
- **La reproducción visual exacta requiere conservar la plantilla de esa versión o guardar el PDF original.** No se desarrolló un generador nuevo de PDF.

**Cierre.**
- Una Orden cerrada no cambia y no admite registros nuevos, salvo los eventos de su propio cierre.

**Acceso.**
- El rol `rma_backend` no borra y no actualiza las tablas inmutables ni los saldos.
- `anon`, `authenticated` y `service_role` no tienen USAGE sobre el esquema.
- Las funciones que tocan columnas protegidas son `security definer` con `search_path` fijo.

---

## 5. Reglas que deben implementar los servicios FastAPI

1. **Una transacción por comando,** con acción, cambios, movimientos, documentos y eventos. Resuelve la doble escritura de los pasos 210 y 211.
2. **Bloqueo previo,** en este orden: Orden, Cliente, Documento y Equipo (si cambian), insumos por `clave` ascendente. La regla completa, las altas y los modos de bloqueo están en [`e4-e7-diseno-integrado.md`](e4-e7-diseno-integrado.md), sección 13.7.
3. **Idempotencia:**
   - insertar la acción con su clave al comienzo;
   - ante una violación de unicidad, devolver la `respuesta` de la acción confirmada;
   - completar `respuesta` y `orden_id` al final.
4. **Rechazos:** revertir la transacción y registrar en una nueva la acción `RECHAZADA` y, si corresponde, `auditoria_tecnica`.
5. **Reglas de negocio:**
   - permisos por rol;
   - reserva y consumo con override según P-06;
   - devolución de dinero sin superar el saldo a favor;
   - descuento sin dejar el total por debajo de lo cobrado;
   - check-in según el origen;
   - garantía sugerida al registrar el check-in.
6. **Versiones:** crear la versión 1 junto con el Detalle y la n+1 al redefinir. La vigente sale de `v_detalle_version_vigente`.
7. **Documentos:** comprobante de entrega con el texto legal vigente y registro de `plantilla_version` cuando se conoce (el dominio todavía no la registra) (cambios H-2 y H-3).
8. **Ajuste negativo:** rechazarlo antes que la base, con un mensaje claro (cambio H-1).
9. **Cierre:** la actualización que cierra la Orden es la última de la transacción.
10. **Historial visible:** escribir `historial_*` en los eventos que hoy aparecen y leer `v_historial_visible`.
11. **Libro de inventario:** nunca usar `INSERT ... ON CONFLICT`.
12. **Conexión por el pooler en modo transacción:**
    - sin sentencias preparadas del lado del servidor (en asyncpg, `statement_cache_size=0`; en psycopg, `prepare_threshold=None`);
    - sin estado de sesión: nada de `SET` sin `LOCAL`, de bloqueos asesores de sesión ni de tablas temporales entre transacciones.

---

## 6. Auditoría y pruebas

### Resultado de la auditoría

| Área | Resultado | Probado localmente | A verificar en Supabase |
|---|---|---|---|
| Dependencias y orden de creación | Correcto; sin ciclos entre tablas | Sí: 12 migraciones sobre base vacía, varias veces | `db push --dry-run` |
| Claves foráneas e índices | 100 claves foráneas; 3 índices por Orden agregados en la auditoría (tomas, Ejecuciones, movimientos); 48 claves sin índice, justificadas | Sí | Informe del asesor de rendimiento |
| Restricciones y triggers de inventario | Correctos | Sí: `20_inventario.sql`, `40_operaciones_backend.sql` y concurrencia | — |
| Reservas y consumos | Correctos; no se puede cerrar más de lo reservado ni dejar el disponible negativo | Sí, también con transacciones simultáneas | — |
| Inmutabilidad | Correcta para eventos, documentos, movimientos, versiones y textos legales | Sí | — |
| Idempotencia | **Corregida en la auditoría:** la acción no podía completar su respuesta; ahora lo hace una sola vez | Sí, también en paralelo | — |
| `ON CONFLICT` sobre el libro | **Corregido en la auditoría:** podía aplicar saldos de un movimiento descartado; ahora se rechaza el código repetido | Sí: el reintento no cambia el stock | — |
| Orden abierta y fotos | Reforzado con bloqueo de la Orden | Sí | — |
| Permisos de `rma` y del usuario de FastAPI | Correctos; `service_role` también sin acceso | Sí, con roles simulados y un usuario de conexión `in role rma_backend` | Con los roles reales de Supabase |
| Compatibilidad con Supabase | Sintaxis válida en PostgreSQL 17.10; usa `NULLS NOT DISTINCT` (PostgreSQL 15 o posterior), `gen_random_uuid()` nativo y funciones sin `search_path` mutable | Sí, en PostgreSQL 17.10 | Versión del proyecto; permiso de `postgres` para crear el rol |
| Pooler en modo transacción | El esquema solo usa bloqueos de transacción, sin estado de sesión | No: las pruebas usaron conexiones directas | Conexión de `rma_api` por Supavisor y prueba de concurrencia a través del pooler |

### Pruebas locales

El servidor fue PostgreSQL 17.10 real, el binario oficial del paquete `embedded-postgres` 17.10.0-beta.17, en un clúster descartable.

| Prueba | Resultado |
|---|---|
| Construcción desde una base vacía: 12 migraciones, 45 tablas | Correcto |
| `10_esquema.sql`: tablas, comentarios, ciclos, datos de referencia, acceso | Correcto |
| `20_inventario.sql`: saldos, vínculos, ajuste negativo, override, conciliación, inmutabilidad | Correcto |
| `30_unicidad_eventos.sql`: documentos, exclusividades, versiones, idempotencia, eventos, pagos, documentos, cierre | Correcto |
| `40_operaciones_backend.sql`: operaciones reales como `rma_backend` (acción completada, pago, devolución, anulación, documento de Cliente, fotos, `ON CONFLICT` en el libro, eventos, borrado denegado, `service_role`) | Correcto |
| Cargas iniciales aplicadas dos veces: sin cambios y `verificar_integridad()` vacía | Correcto |
| `probar_concurrencia.cjs`, como `rma_backend`: reservas, ajuste negativo frente a ingreso, Ejecuciones, idempotencia, eventos, conciliación | Correcto |
| Las utilidades de prueba detectan una sentencia que no falla, un código de error distinto y un valor distinto | Correcto |

### Aplicación en Supabase DEV/UAT (02/11/2026)

Proyecto `rt-rma-db` (`okcscsglnujnxtgobjfw`), PostgreSQL 17.11, usado como entorno DEV/UAT.

| Verificación | Resultado |
|---|---|
| `db push --remote` de las 12 migraciones | Aplicadas sin errores; las 12 figuran en el historial de migraciones |
| Objetos | 45 tablas, 6 vistas, 16 funciones con `search_path` fijo, 68 triggers, 143 índices (8 únicos parciales); restricciones: 45 PK, 100 FK, 39 únicas, 137 CHECK. Iguales a la base local |
| Comentarios | 524; ninguna tabla, vista o columna sin comentario |
| Rol `rma_backend` | Creado, sin inicio de sesión |
| Acceso | `anon`, `authenticated` y `service_role` sin USAGE sobre `rma`; `rma_backend` no actualiza el libro ni los saldos y no borra eventos |
| Datos de referencia | 4 roles, DNI, 51 tipos de evento de negocio y 1 técnico, 84 equivalencias |
| Cargas operativas | 5 medios de pago, empresa, Términos y Condiciones v1 (idénticos al texto del frontend: 19 apartados, 2 destacados), 36 modelos técnicos, 4 motivos de ajuste aprobados. Sin Órdenes, Clientes, insumos, movimientos ni usuarios |
| Pruebas 10, 20, 30 y 40, en una transacción con ROLLBACK (`scripts/armar_pruebas_remotas.cjs`) | Todas correctas, incluida la restricción de disponible negativo y las operaciones como `rma_backend` |
| ROLLBACK verificado | Sin esquema `rma_pruebas`, sin la membresía temporal y con todas las tablas operativas vacías. Solo avanzó la secuencia de Órdenes, que no es transaccional |
| Asesores de Supabase | Ningún problema de seguridad. 100 avisos informativos de rendimiento, esperados: 59 claves foráneas sin índice que las cubra y 41 índices sin uso en una base vacía |

### Pendientes

- **Supabase local** (`supabase start`, `db reset`): requiere Docker.
- **Usuario `rma_api` y conexión por Supavisor:** resueltos el 02/11/2026. `rma_api` está creado con credencial en GCP Secret Manager (`rma-uat-database-url`) y verificado por el Transaction Pooler con TLS validado contra `supabase/certs/supabase-ca.crt`, incluido el nombre del host, con permisos y bloqueos correctos y sin dejar datos.
- **Volumen real,** en especial `v_orden_saldo` y `verificar_integridad()`.
- **Importación de copias de UAT** e ida y vuelta con el JSON. Requiere el repositorio PostgreSQL del backend.

---

## 7. Riesgos técnicos

1. **Plantillas de documentos.** Mientras la plantilla viva en el frontend, cambiarla altera la reimpresión de documentos ya emitidos, salvo que se conserve la versión anterior o se guarde el PDF.
2. **Orden del cierre.** El cierre de la Orden debe ser la última escritura de su transacción.
3. **Vistas de recálculo.** `verificar_integridad()` y `v_orden_saldo` recalculan todo: sirven para verificaciones; para pantallas, conviene filtrar por Orden.
4. **Override.** El impacto confirmado al autorizarlo puede diferir de la reserva real al iniciar, como hoy.
5. **Pruebas en remoto.** Las secuencias no son transaccionales: correr las pruebas avanza la numeración de Órdenes aunque todo se revierta. No se corren en producción.
6. **Herramienta de concurrencia.** La prueba necesita el paquete `pg`, que no es dependencia del proyecto.
