# Discovery integral de garantías (REQ015, con REQ007.3)

**Preparado:** 12/12/2026, como Entregable C del discovery de Recepción ([`recepcion-discovery.md`](recepcion-discovery.md)). Bloque independiente: su complejidad no retrasa las entregas 1 a 3. Borrador local; no se implementa nada ni se eliminan datos o estructuras.

**Base:**
- `rt-rma-mvp` `mvp-v2` `d8d39fb`;
- `business/` sincronizado con `rt-rma-app` `a0f8d17`;
- datos del UAT consultados en solo lectura el 12/12/2026.

**Clasificación:** **C** conservar · **A** adaptar · **D** deprecar (se conserva solo para leer lo histórico) · **E** eliminar · **RD** requiere decisión.

Rutas: backend relativo a `app/backend/app/`, frontend a `app/frontend/src/`, migraciones a `supabase/migrations/`.

---

## 1. Resumen

**Modelo objetivo:**
- una sola garantía por Orden, determinada por el resultado del check-in de ingreso;
- sin garantías por trabajo;
- trazabilidad de la Garantía RMA (Orden y trabajos de origen) conservada.

**Situación actual:**

1. **La garantía es por trabajo, y lo dice una regla.** BR-REP-041 establece: «La garantía se asigna a cada Detalle de reparación, no solo a la Orden». La política está en cada Tipo + Variante (con check-in 90, sin check-in 30) y cada trabajo guarda su plazo sugerido, su plazo definitivo y sus ajustes manuales.
2. **El check-in ya es un dato de la Orden.** Hay un único resultado vigente por Orden, que al registrarse **se copia como plazo a cada trabajo** (`reaplicar_garantia_sugerida`). El factor que decide la garantía ya está al nivel correcto; lo que se reparte es el plazo.
3. **El check-in hoy no es de ingreso.** Se registra en cualquier momento entre el alta y la entrega (DEC-AJ-39), se corrige con motivo (DEC-MI-05) y bloquea la entrega si algún trabajo tiene garantía (PROC-REP-269). REQ007 solo agregó cargarlo en el alta, con «Sin registrar ahora» como opción.
4. **El «No realizado» histórico significa «no se pudo comprobar»,** no «falla comprobada». Lo dicen el comentario de `rma.checkin` y la interfaz («No verificable: no fue posible comprobarlas»). **No debe convertirse en NO OK.**
5. **Los Términos y Condiciones contradicen la regla vigente.** La versión 2, apartado 6, dice que los equipos sin posibilidad de pruebas funcionales «no cuentan con garantía», pero hoy un check-in no realizado da 30 días. Está pendiente desde P-08.
6. **Inconsistencia sin check-in:** un Tipo del catálogo nace con el plazo genérico (90), pero «Otros» nace con 30. «Sin check-in = 30 días» solo es exacto para «Otros» y para «No realizado».
7. **Cuatro vocabularios para el mismo dato:**
   - «Realizado / No realizado / Sin registrar ahora» en el alta y la Orden de Recepción;
   - «Verificado / No verificable / Pendiente» en la Orden;
   - «Funciones básicas verificadas / No se pudieron verificar» en la entrega;
   - la pregunta histórica de DEC-AJ-07.

   **Los documentos emitidos guardan solo el booleano** y el texto lo pone el código que los dibuja. Cambiar el texto de forma global modificaría lo que muestran comprobantes ya firmados.

**Datos del UAT (12/12/2026, solo lectura):**

| Dato | Valor |
|---|---|
| Órdenes | 75 (73 de clientes externos, 2 internas RT, **0 de Garantía RMA**) |
| Órdenes con check-in | 66 |
| Registros de check-in | 66: 63 «Realizado» y 3 «No realizado»; ninguno corregido |
| Trabajos | 85 |
| Ajustes manuales de garantía | **35**, es decir que Recepción cambia la garantía en muchos trabajos. Apoya la simplificación |
| Plazos usados | 30, 90 y 180 días |
| Vínculos de Garantía RMA, excepciones y reclamos | 0 |
| Salidas (entregas o devoluciones) | 65 |

Que no haya Órdenes de Garantía RMA ni reclamos en el UAT simplifica la migración allí. Producción todavía no tiene datos ([`DESPLIEGUE_PRODUCCION.md`](DESPLIEGUE_PRODUCCION.md)).

---

## 2. Inventario de funcionalidades actuales

### 2.1 Entidades y tablas

| Elemento | Ubicación | Hoy | Clas. | Justificación |
|---|---|---|---|---|
| `detalle.garantia_dias` (NOT NULL), `garantia_dias_sugerida` | `domain/models/reparacion.py:241-246`; `20261102000600_m2…:438-481` | Plazo definitivo y sugerido del trabajo | D | Pasa a la Orden. Lo leen documentos, vigencia RMA, antecedentes y `{garantia_hasta}` |
| `detalle.garantia_con_checkin`, `garantia_sin_checkin`, `politica_garantia_rma` | `reparacion.py:247-251`; `20261113000300_politica_garantia.sql:31-41` | Copia de la política del Tipo | D (RMA: RD) | Foto histórica de la política aplicada |
| `detalle_version.garantia_dias` y vista `v_detalle_version_vigente` | `m2…:527`; `20261102001000_vistas_conciliacion.sql` | Versión inmutable | D | La vista expone la columna |
| `rma.ajuste_garantia` + `AjusteGarantia` (inmutable, EV-REP-034) | `m2…:588-613`; `reparacion.py:158-165` | Ajuste manual por trabajo con motivo | D + equivalente por Orden (A) | Se conserva el patrón: append-only, motivo, usuario, anterior y nuevo |
| `tipo_reparacion.garantia_con_checkin` / `garantia_sin_checkin` (90/30) | `catalogos.py:40-41`; `20261113000300…:16-26` | Plazos por Tipo + Variante | **RD** | ¿La duración sale de un parámetro general o sigue por Tipo? |
| `tipo_reparacion.garantia_dias` (genérico, oculto desde DEC-CFG-06) | `catalogos.py:34`; `m6…:113` | Plazo sin check-in | D/RD | Origen de la inconsistencia del punto 6 |
| `tipo_reparacion.politica_garantia_rma` | `catalogos.py:42` | NUEVO_PLAZO / PLAZO_RESTANTE / SIN_GARANTIA | RD | ABI-38 |
| `rma.checkin` (`realizado` bool, usuario, fecha, motivo, observaciones; inmutable) | `m2…:317-338`; `20261129000100_checkin_observaciones.sql` | Registros del check-in | **A** | Se agrega `resultado` sin reescribir `realizado` |
| `DatosRecepcion.checkin` (`True`/`False`/`None`) | `domain/models/recepcion.py:34-45` | Check-in vigente | A | Pasa a un resultado (OK / NO OK / lo que decida el PO) |
| `recepcion.checkin_ingreso` | `m2…:183` | Check-in anterior a UAT-009 | D | Se lee cuando no hay registros |
| `recepcion.funcionalidades_verificadas` (DEC-AJ-07, retirada) | `20261123000200…:31-38` | Pregunta informativa | D | **No es un check-in**: no se usa como OK / NO OK |
| `salida.registrada_en` | `m2…:367` | Inicio de la vigencia | C | Ajustar el comentario («de cada trabajo») |
| `orden.origen = RMA_GARANTIA_REPARACION`, `orden_origen_id` | `m2…:22, 67-68, 136-143` | Orden de Garantía RMA | C | Trazabilidad |
| `rma.orden_detalle_origen` (vínculo + foto de vigencia y excepción) | `m2…:495-513`; `20261111000100…:16-50` | Trabajos de origen reclamados | C (vínculo) / A (vigencia) | Reincidencias, calidad y técnicos |
| `detalle.detalle_origen_id` | `reparacion.py:286-288` | Trabajo nuevo → trabajo de origen | C | Ídem |
| `rma.reclamo_garantia` (vigencias jsonb, inmutable) | `20261113000400_reclamos_garantia.sql` | Reclamos rechazados | C/A | Los nuevos guardan la vigencia de la Orden |
| `documento_emitido.contenido` (garantía y check-in por trabajo) | `m4…:196, 229` | Documentos emitidos | C | Inmutables; no se tocan |
| `ContenidoGarantia` / certificado GARANTIA | `domain/models/documentos.py:151-162` | Ya no se emite (DEC-AJ-04) | D | Solo para leer los emitidos |
| `empresa.condiciones_garantia` | `catalogos.py:348-364` | Texto comercial | C/A | Revisar el texto |
| `texto_legal` v1 (180 días) y v2 (garantía por trabajo; apartado 6) | seed `02_terminos_condiciones.sql`; `20261123000300…:15-48`; `app/datos/terminos_condiciones_v2.json` | Términos versionados | A | Hace falta una v3; los emitidos conservan la suya |
| Constantes `GARANTIA_CON_CHECKIN_DIAS=90`, `SIN=30`, `MAXIMA=730` | `domain/garantia.py:17-20` | Valores por defecto y tope | A | Parámetros de la garantía de la Orden |
| Plantilla WhatsApp GARANTIA y `{garantia_hasta}` (máximo entre trabajos) | `domain/models/comunicaciones.py:40, 100-104`; `services/comunicaciones.py:76-90` | Oculta (DEC-CFG-08) | A | Vencimiento de la Orden |
| Eventos EV-REP-033, 034, 047, 052 | `20261102001200_datos_referencia.sql`; `it1_alineacion_v14.sql` | Check-in, ajuste, inicio RMA, excepción | C/A | EV-REP-034 con nueva fuente por Orden |

### 2.2 Tipos de reparación y parametrizaciones

- La garantía vive en cada fila de `tipo_reparacion`, es decir Tipo + Variante (DEC-AJ-31).
- **No hay garantía por Modelo, por producto ni en la matriz de precios** (`20261124000300_precio_por_modelo.sql` no tiene columnas de garantía).
- La carga inicial del catálogo crea las variantes con 90 y 30 y el genérico en 90 (`application/catalogo_reparaciones.py:264-291`). Las garantías particulares siguen pendientes (P-24).
- En pantalla aparecen «Garantía con check-in (días)» y «Garantía sin check-in (días)» (`features/configuracion/TiposReparacion.tsx`, `CatalogoTiposReparacion.tsx`).
- «Otros» usa genérico 30 y con/sin 90/30 (`services/reparaciones.py:282-295`).
- `tiene_garantia()`: con 0 y 0 el check-in no se exige (`services/garantias.py:48-74`).

**Clasificación:** RD. Si la duración pasa a un parámetro general, los campos del Tipo se deprecan (D) y la pantalla los deja de mostrar; si sigue por Tipo, se adaptan (A).

### 2.3 Check-in y revisiones técnicas

| Elemento | Ubicación | Clas. |
|---|---|---|
| `checkin_registrable` (Cliente Externo, abierta, sin entrega) | `services/garantias.py:80-95` | A/RD (corrección posterior) |
| `exigir_checkin_para_entrega`, PROC-REP-269, situación `PENDIENTE_CHECKIN` | `garantias.py:98-126`; `application/situacion.py:94-96` | RD (si el check-in es de ingreso, ¿sigue bloqueando la entrega?) |
| `registrar_checkin_de_entrega` (corrección con motivo; reaplica la garantía por trabajo) | `garantias.py:129-188` | A (recalcula la garantía de la Orden) |
| Check-in dentro del formulario de entrega (DEC-AJ-04) | `services/entrega.py:83-160`; `AccionesOrden.tsx:1177-1336` | RD |
| Acción `REGISTRAR_CHECKIN` y modal «Registrar / Corregir Check-in» | `application/acciones.py:176`; `AccionesOrden.tsx:1359-1526` | A |
| Revisión técnica | Sin relación con el check-in ni con la garantía | C (fuera de alcance) |
| Orden de Garantía RMA | No tiene check-in (`requiere_checkin_en_entrega=False`, `domain/politicas.py:102-110`) | RD |

### 2.4 Nueva Orden, definición, redefinición y adicionales

| Flujo | Hoy | Clas. |
|---|---|---|
| Alta en una pantalla (`ingreso_completo`) | Cada reparación con un campo «Garantía (días)» editable y «Motivo del cambio de garantía». El check-in del alta reaplica 90/30 y el ajuste se registra con motivo (`application/alta_recepcion.py:54-223`; `SeccionesAlta.tsx:80-224`; `altaUnaPantalla.ts:24-120`) | A: una sola garantía de la Orden, sugerida por el check-in; el campo por reparación desaparece |
| Definir un trabajo (PROC-REP-070/075) | Plazo sugerido según el check-in vigente (`services/reparaciones.py:424-466`) | A |
| Redefinir (PROC-REP-127) | Toma la política del Tipo nuevo (`services/redefinicion.py:303-316`) | A |
| Ajuste manual | `POST /details/{d}/warranty`; antes de la entrega, entre 0 y 730, con motivo; `GARANTIA_AJUSTAR` (Recepción, Coordinación) | A: pasa a ajuste de la Orden; se conservan tope, motivo, permiso y auditoría |
| Trabajos adicionales | Toman el plazo del check-in vigente (DEC-AJ-39 (3)) | RD (¿heredan la garantía de la Orden?) |

### 2.5 Documentos

| Documento | Hoy | Clas. |
|---|---|---|
| Orden de Recepción (DEC-AJ-84) | Garantía por reparación («90 días» o «Sin garantía») y check-in «Realizado / No realizado» (`services/documentos.py:381-420, 842-890`; `application/documentos_pdf.py:593-598, 719-760`) | A: una sola garantía de la Orden; los emitidos no cambian |
| Comprobante de entrega y garantía (DEC-AJ-04) | Garantía y vencimiento por trabajo, check-in, condiciones y términos (`services/documentos.py:574-662`; `DocumentosOrden.tsx:1600-1665`) | A |
| Comparación de versiones (`mismo_contenido`) | Quita `garantia_dias` para comparar (`services/documentos.py:1214-1242`) | A |
| `aplicar_politica_garantia_rma` | Al emitir el comprobante final de una Orden RMA | RD (ABI-38) |
| Certificado GARANTIA | Solo los ya emitidos | D |

### 2.6 Inicio, vencimiento y vigencia

- **Inicio:** siempre la entrega al cliente (BR-REP-041; `services/ordenes.py:387-400`).
- **Vencimiento:** el día local de la entrega más N días, con el último día inclusive (`domain/garantia.py:46-61`). Con 0 días, o sin entrega, no hay garantía. **C** (el inicio, a confirmar con el PO).
- **Dónde se usa el cálculo:** en tres lugares (comprobante de entrega, vigencia RMA y `{garantia_hasta}`). El vencimiento no se guarda: solo queda guardado en `orden_detalle_origen`, en los reclamos y en los documentos.

### 2.7 Órdenes de Garantía RMA

| Elemento | Hoy | Clas. |
|---|---|---|
| Creación desde una Orden entregada, eligiendo de 1 a N trabajos de origen (`services/ordenes.py:452-661`; `POST /orders/{id}/warranty-rma`) | — | C |
| Elegibilidad **por cada trabajo de origen** con su plazo; si uno está vencido sin excepción, se rechaza todo (DC15B, DEC-IT1-03) | `services/ordenes.py:403-434, 534-580` | A: la vigencia sale de la Orden de origen; se siguen eligiendo los trabajos |
| Excepción por trabajo vencido, con motivo (DEC-IT1-01) | `services/ordenes.py:488-531` | RD (¿por Orden o por trabajo?) |
| Trabajo nuevo → trabajo de origen (BR-REP-019) | `services/reparaciones.py:848-878` | **C**: reincidencias, calidad y desempeño de los técnicos |
| Reclamos rechazados (DEC-MI-02) | `application/reclamos.py` | C/A |
| Garantía de los trabajos de una Orden RMA | Política por Tipo, sin valor inicial (ABI-38) | RD |
| Reporte «Reprocesos y garantías» | Cuenta Garantías RMA y excepciones; ningún reporte cruza el técnico del trabajo de origen | C + RD (reporte nuevo) |
| ABI-21 | Es la entrada automática a la cola de la Garantía RMA, no la elegibilidad | C (fuera de alcance) |

### 2.8 Historial, auditoría, reportes, endpoints, componentes y permisos

- **Auditoría:** `ajuste_garantia` (D, con equivalente por Orden), `checkin` (A), versiones de trabajo (D).
- **Reportes:** reporte operativo (C), antecedentes del equipo con garantía por trabajo (A). El reporte RMA-REPORT-01 no está en esta rama: no se verificó si lee `detalle.garantia_dias`.
- **Endpoints:** `POST /api/orders` (alta), `/checkin`, `/details/{d}/warranty`, `/warranty-rma`, entrega con check-in, `/api/warranty-claims`, `/api/reports/operational`, `/api/equipment/history`, Tipos y Términos en Configuración. Los campos relacionados de `OrdenOut` están en `api/schemas.py:1604-2868`.
- **Componentes:** `SeccionesAlta`, `altaUnaPantalla`, `CustodiaOrden`, `AccionesOrden`, `DetalleOrden`, `DocumentosOrden`, `ordenRecepcion.ts`, `entrega.ts`, `terminosCondiciones.ts`, `AntecedentesEquipo`, `ReclamoRechazado`, `Reportes`, `TiposReparacion`, `CatalogoTiposReparacion`, `etiquetas.ts`.

**Permisos:**

| Permiso | Roles predeterminados | Clas. |
|---|---|---|
| `CHECKIN` | Administración, Recepción | A (al ingreso); RD (corrección) |
| `GARANTIA_AJUSTAR` | Recepción, Coordinación | A (por Orden) |
| `GARANTIA_RMA_CREAR` | Recepción | C |
| `GARANTIA_EXCEPCION` | Recepción, Coordinación, Administración | C/RD |
| `RECLAMO_CONTINUAR` | Recepción | C |
| `RECLAMOS_CONSULTAR` | Recepción, Coordinación, Administración | C |
| `TIPOS_REPARACION` | Administración | RD |

### 2.9 Reglas, decisiones y pruebas

| Clas. | Reglas y decisiones |
|---|---|
| A (se reemplazan) | BR-REP-041 (garantía por Detalle), DC15A, DEC-MI-01, DEC-CFG-06, DEC-AJ-39 (estados del check-in), UAT-I01 |
| A | BR-REP-015, 019, 039, 040, 045, 047; DC15B; DEC-AJ-04, 09, 25, 31, 83, 84 |
| RD | DEC-IT1-03 (vigencia por trabajo), DEC-MI-05 (corrección del check-in), ABI-38 (política RMA), ABI-39 (plazo sin check-in), P-08 (apartado 6 de los Términos), BF-16 («garantía por equipo», postergada: antecedente directo de REQ015) |
| C | DEC-IT1-01, DEC-MI-02, DEC-CFG-08, ABI-21 |
| D | DEC-AJ-07 |
| Revisar | ABI-03, 32, 33 y 37 (cerrados con el modelo por trabajo) |

**Pruebas:**
- Unos 75 archivos de pruebas del backend mencionan la garantía o el check-in. Los principales son `test_garantia_checkin.py`, `test_entrega_y_garantia.py`, `test_politica_garantia.py`, `test_iteracion1_v14.py` y `test_uat_entrega2_alta.py`, y en PostgreSQL `test_garantias_tipo_postgres.py` y `test_checkin_orden_postgres.py`.
- En el frontend: `checkin`, `entrega`, `terminos`, `uat-entrega2-*` y `whatsapp`.
- Cambiar sus expectativas requiere aprobación (AGENTS.md).
- **Se conservan** los corpus de datos anteriores (`corpus_ordenes.py`, `datos_anteriores.py`): prueban que lo histórico sigue cargando.

---

## 3. Modelo objetivo propuesto

1. **Garantía de la Orden:** días sugeridos, días definitivos, fuente (resultado del check-in y parámetro aplicado) y ajustes manuales con motivo, append-only.
2. **Regla:** el resultado vigente del check-in de ingreso determina los días sugeridos con un parámetro general (o por Tipo, según D-G11).
3. **Excepción comercial:** un ajuste manual de la Orden con motivo, tope de 730 días y `GARANTIA_AJUSTAR`.
4. **Inicio y vencimiento:** desde la entrega, último día inclusive (sin cambios).
5. **Cobertura:** los trabajos realizados y los repuestos colocados en la Orden, como dicen los Términos (a confirmar, D-G9). Una devolución sin reparación no tiene garantía.
6. **Garantía RMA:** la vigencia es la de la Orden de origen. Se sigue eligiendo qué trabajos se reclaman y se siguen guardando el vínculo y el trabajo de origen, para la trazabilidad.
7. **Pantallas y documentos:**
   - Nueva Orden muestra una sola garantía, sugerida por el check-in y editable con motivo.
   - La Orden de Recepción y el comprobante de entrega muestran una línea de garantía de la Orden.
   - La garantía por reparación deja de mostrarse en las Órdenes nuevas.

### Check-in de ingreso (REQ007.3)

**Hoy:** `realizado` = verdadero, falso o sin registrar.

**Propuesta de resultados**, que define el PO (D-G4):

| Resultado | Significado | Texto propuesto para el cliente |
|---|---|---|
| `OK` | Se comprobaron las funciones básicas y funcionan | «Check-in OK: se comprobaron las funciones básicas del equipo al ingresar y funcionan correctamente.» |
| `NO_OK` | Se comprobaron y presentan fallas | «Check-in NO OK: al ingresar se comprobó que el equipo presenta fallas en: {observaciones}.» |
| `NO_COMPROBABLE` (si el PO lo aprueba) | No se pudo comprobar (apagado, bloqueado, sin batería) | «Sin comprobación: al ingresar no fue posible comprobar el funcionamiento del equipo ({motivo}).» |
| Sin registrar | Todavía no se registró | Según D-G3 (o se exige al crear la Orden) |

**Registros históricos:**
- `realizado=false` se muestra como «No verificable (registro anterior)»;
- `realizado=true`, como «Verificado (registro anterior)»;
- nunca se convierten en NO OK ni en OK.

**Si REQ007.3 debe salir antes que REQ015:** se cambian solo los textos del alta, con una advertencia clara.
- **Lo que no se puede hacer:** renombrar «No realizado» como «Check-in NO OK» sobre el mismo booleano. Cambiaría el significado de los 3 registros existentes y de los documentos ya emitidos.
- **Recomendación:** implementar REQ007.3 junto con REQ015. Si hace falta antes, agregar ya la columna `resultado` (migración aditiva), sin tocar la garantía.

---

## 4. Migración y compatibilidad

Principios:
- cambios aditivos;
- sin reescribir filas inmutables;
- un discriminador explícito por Orden;
- una fecha de corte;
- ninguna Orden mezcla los dos modelos.

1. **Discriminador:** `orden.modelo_garantia` con `POR_DETALLE` (todas las existentes) y `POR_ORDEN` (las nuevas desde el corte). Todo cálculo (documentos, vigencia RMA, `{garantia_hasta}`, antecedentes) elige la ruta según este valor.
2. **Garantía de la Orden:** columnas en `orden` (o una tabla `garantia_orden`) y `ajuste_garantia_orden` append-only con trigger de inmutabilidad, grants y evento. El vencimiento se sigue calculando desde `salida.registrada_en`.
3. **Check-in:** columna `resultado` en `rma.checkin`, **sin completarla en los registros anteriores**. Los textos dependen de `resultado` o del formato del documento, para que los comprobantes emitidos no cambien.
4. **Órdenes abiertas al corte:** se recomienda que terminen con el modelo heredado (D-G15). Así no cambia lo que ya se informó al cliente en la Orden de Recepción.
5. **Garantía RMA:** si el origen es `POR_DETALLE`, la vigencia se evalúa por trabajo, como hoy; si es `POR_ORDEN`, se usa la de la Orden. En los dos casos se conservan `orden_detalle_origen` y `detalle_origen_id`.
6. **Columnas NOT NULL por trabajo:** mientras existan, las Órdenes `POR_ORDEN` escriben en `detalle.garantia_dias` el valor de la Orden, como copia derivada y documentada. La otra opción es pasarlas a nullable después de revisar todos los lectores.
7. **Fin del modelo heredado:** cuando vence la última garantía `POR_DETALLE` (entrega + hasta 730 días), se retiran del código las rutas de escritura y cálculo heredadas.
   - **Columnas y tablas no se eliminan:** las referencian FKs, documentos y reclamos.
   - Así se evita mantener indefinidamente dos modelos funcionales: el heredado queda solo como lectura.
8. **Términos y Condiciones v3,** publicada desde Configuración. Los comprobantes emitidos conservan v1 o v2.
9. **Scripts del UAT** (reinicio, inicialización, migración a São Paulo): sumar las tablas nuevas.

**Dependencias que impiden eliminar ya:**
- FKs y triggers de inmutabilidad: `ajuste_garantia`, `orden_detalle_origen`, `checkin`, `reclamo_garantia`, `detalle_version`;
- columnas NOT NULL;
- la vista `v_detalle_version_vigente`;
- los documentos emitidos;
- la vigencia RMA de las Órdenes entregadas;
- los lectores `{garantia_hasta}`, antecedentes, reporte, política RMA y `tiene_garantia`;
- los almacenamientos JSON y PostgreSQL;
- los scripts del UAT y los corpus de pruebas.

**Complejidad estimada:** alta. Toca dominio, persistencia (migración aditiva), documentos, Configuración, pruebas y `business/`, con reemplazo de reglas en `rt-rma-app`.

---

## 5. Decisiones pendientes del PO (D-G)

1. **D-G1.** Duración con **Check-in OK** (hoy 90 por defecto).
2. **D-G2.** Duración con **Check-in NO OK** (hoy «No realizado» da 30; los Términos v2 dicen «sin garantía», P-08).
3. **D-G3.** **Sin check-in:** ¿se puede crear la Orden sin registrarlo? Si se puede, ¿qué garantía tiene? (Hoy: genérico del Tipo, unos 90, o 30 en «Otros»; ABI-39.)
4. **D-G4.** **«No se pudo comprobar» frente a «falla comprobada»:** ¿son dos resultados distintos (`NO_COMPROBABLE` y `NO_OK`)? ¿Cuántos valores tiene el check-in?
5. **D-G5.** **Corrección posterior del check-in:** ¿se permite después del ingreso? ¿Hasta cuándo y quién? ¿Recalcula la garantía o la congela? ¿Sugiere una versión nueva de la Orden de Recepción?
6. **D-G6.** ¿Se mantiene la **exigencia del check-in para entregar** (PROC-REP-269) y su registro dentro de la entrega (DEC-AJ-04)?
7. **D-G7.** **Excepciones comerciales:** ajuste manual de la garantía de la Orden. ¿Quién, con qué tope (730) y con motivo?
8. **D-G8.** **Inicio y vencimiento:** ¿desde la entrega, con el último día inclusive?
9. **D-G9.** **Alcance de la cobertura:** ¿los trabajos realizados y los repuestos colocados, o el equipo completo?
10. **D-G10.** Trabajos **adicionales**, agregados después o **cancelados:** ¿heredan la garantía de la Orden sin cambiarla?
11. **D-G11.** **Duración por parámetro general o por Tipo.** Si es por Tipo, ¿cuál rige con trabajos de distinto Tipo (por ejemplo, el máximo)? ¿Qué pasa con los campos de garantía de los Tipos y con P-24?
12. **D-G12.** **Órdenes internas RT:** ¿tienen garantía?
13. **D-G13.** **Garantía RMA, elegibilidad:** vigencia de la Orden de origen. ¿Se siguen eligiendo los trabajos reclamados? ¿La excepción por vencimiento es por Orden o por trabajo?
14. **D-G14.** **Garantía RMA, su propia garantía:** nuevo plazo, plazo restante o sin garantía. ¿Tiene check-in de ingreso? (ABI-38.)
15. **D-G15.** **Órdenes abiertas al corte:** ¿terminan con el modelo heredado (recomendado) o se convierten?
16. **D-G16.** **Textos de OK / NO OK** en la interfaz, la Orden de Recepción y el comprobante de entrega, y cómo se muestran los registros históricos (propuesta en la sección 3).
17. **D-G17.** **Términos y Condiciones v3:** apartado 1 (una sola garantía) y apartado 6 (P-08).
18. **D-G18.** ¿La Orden de Recepción muestra la garantía definitiva, o «a confirmar» si falta el check-in?
19. **D-G19.** ¿Se reactiva la plantilla de WhatsApp GARANTIA con el vencimiento de la Orden?
20. **D-G20.** ¿Se agrega un reporte de reincidencias por técnico y por trabajo, usando el trabajo de origen?
21. **D-G21.** Confirmar que la pregunta histórica de DEC-AJ-07 (`funcionalidades_verificadas`) no se usa como check-in.
22. **D-G22.** ¿REQ007.3 sale junto con REQ015 (recomendado) o antes, con la columna `resultado` y solo los textos nuevos?

## 6. No verificado

- Si RMA-REPORT-01 (ramas locales sin integrar) lee `detalle.garantia_dias`.
- El comprobante de entrega en PDF del lado del servidor: se imprime desde el navegador.
- Que el `registrado_en` del check-in del alta coincida con la creación de la Orden en los datos reales: el código usa la misma fecha.
- No se ejecutaron pruebas; las cantidades de archivos de prueba salen de búsquedas de texto.
