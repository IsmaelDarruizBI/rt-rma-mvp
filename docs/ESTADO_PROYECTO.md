# Estado del proyecto Rosario Tecno RMA

Punto de entrada para retomar el desarrollo. Resume dónde está el proyecto y enlaza la documentación que es fuente de verdad de cada tema; no la reemplaza.

**Última actualización:** 30/12/2026.

- **Hecho:**
  - autenticación real y DC31 desplegadas en UAT (10/11, `00020-tux`);
  - datos de UAT reiniciados a cero Órdenes (10/11);
  - Supabase de São Paulo migrado, validado y en cero Órdenes, con la revisión de corte `00023-zus` sin tráfico (11/11);
  - consolidación técnica (11/11): CI, respaldo cifrado probado, checklist de seguridad, despliegue y deuda técnica ([`CIERRE_CONSOLIDACION_TECNICA.md`](CIERRE_CONSOLIDACION_TECNICA.md));
  - corte del UAT a São Paulo y respaldo diario activo (11/11);
  - **iteración funcional 1 cerrada** (11/11): DC06, DC07, DC11 y DC15B alineadas con V1.4 y las cinco decisiones DEC-IT1-01 a 05 incorporadas en `rt-rma-app` (`708d81b`) e implementadas (sección B);
  - **iteración 1 en UAT** (12/11): migración `20261111000100` en São Paulo, Cloud Run `00027-sas` (`14108ef`) y Vercel `dpl_CdRi5ttvBwRnxfADjtM4yRVjUkS2` (sección B);
  - **macroiteración funcional** (12/11): evaluación técnica, reparaciones adicionales, desistimiento total guiado, antecedentes del equipo, reporte operativo y configuración auditada; integrada en `mvp-v2` (`5c6137e`) con el CI en verde (sección B);
  - **macroiteración en UAT** (12/11): migraciones `20261112000100` y `20261112000200` en São Paulo, Cloud Run `00029-kay` (`5c6137e`) y Vercel `dpl_CRXZubTCVE1ALhZmLe2wHhoZhbWR` (sección B);
  - **UAT validada** (12/11): inicio de sesión de las cuatro cuentas, aislamiento de tokens, lecturas y E2E de la macroiteración con datos ficticios (67 de 67), limpiados después; el UAT volvió a su estado inicial (sección B);
  - **macroiteración integral** (13 a 15/11, rama `feat/macro-integral`): DEC-MI-01 a 16 implementadas, con Compras, lotes y desperdicio, catálogos auditados y consultas configurables; DC12 con la decisión aprobada DEC-MI-16 (tipos de equipo del catálogo de Ventas de Gestión RT, copia de solo lectura), pendiente de qué dato de Ventas es el tipo (ABI-42); QA cerrada con 0 fallas (sección B).
  - **despliegue de la macroiteración integral preparado** (15/11, `prep/despliegue-macro-integral`, publicada e integrada en `mvp-v2` en `16796ee` con CI en verde; sin desplegar): ensayo local completo del despliegue y de la vuelta atrás (56 de 56), una incompatibilidad con la versión publicada corregida, procedimiento, respaldos, reinicio y E2E listos; **DC12 inactiva por ABI-42, sin impedir el resto** (sección B).
  - **macroiteración integral en UAT** (16/11): las 12 migraciones en São Paulo (35), Cloud Run `00031-ror` (`9176921`) y Vercel `dpl_7Zo4UDKAcsUBnHfPf63L2QtU3d3e`; E2E V1.4 67 de 67 e integral 68 de 68 con limpieza selectiva; `OR-000001` intacta; DC12 desactivada por ABI-42 (sección B).
  - **iteración de UX de Recepción cerrada** (16/11, `feat/ux-recepcion` sobre `614d167`, publicada y para integrar en `mvp-v2` por avance rápido con CI en verde; sin desplegar): UX-02 a UX-12, UX-01 documentada sin cambios de código, y las decisiones de cierre DEC-UX-13 (recargo incorporado a los trabajos, ABI-45) y DEC-UX-14 (recargo devuelto en proporción, ABI-44); UX-03 y UX-04 revisadas. Especificación en `rt-rma-app` `spec/ux-recepcion` `ebd0840` (publicada) y `business/` sincronizado. Dos migraciones aditivas, solo locales (`20261116000100` y `20261116000200`) ([`ux-recepcion.md`](ux-recepcion.md); sección B).
  - **iteración de UX de Recepción en UAT** (16/11): las migraciones `20261116000100` y `20261116000200` en São Paulo (37), Cloud Run `00033-fah` (`677dbb1`) y Vercel `dpl_Agpv37uP5wG8uXM3rsUaHQLLbpxB`; E2E UX 47 de 47, V1.4 67 de 67 e integral 68 de 68, cada uno con limpieza selectiva; respaldos y ensayo de restauración en la nube correctos (sección B).
  - **UAT escalado a cero** (16/11, 22:54 UTC): sin etiquetas; mínimo 0 en el servicio y en la revisión publicada `00036-jis`, que tiene la misma imagen que `00033-fah`; control [`verificar_escalado_uat.py`](../supabase/scripts/validacion_uat/verificar_escalado_uat.py) después de cada publicación ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 9).
  - **Bloque C, persistencia de copias de orígenes externos** (17/11, `feat/persistencia-catalogos`, integrada en `mvp-v2` en `fd434ef` con CI en verde): el catálogo de Ventas pasa a PostgreSQL con una reserva entre instancias y un propietario por sincronización (migraciones `20261117000100` y `20261117000200`), sobre un motor común reutilizable por Productos RT; ensayo local de reinicio, fallos y vuelta atrás 26 de 26; QA independiente por fase ([`persistencia-catalogos.md`](persistencia-catalogos.md)).
  - **Bloque C en UAT, C8 aprobado** (18/11): las migraciones `20261117000100` y `20261117000200` en São Paulo (39 migraciones, 71 tablas), Cloud Run `00039-sen` (`fd434ef`), sin cambios en Vercel; la copia del catálogo de Ventas (1489 productos) sobrevive al escalado a cero; E2E UX 47 de 47, V1.4 67 de 67 e integral 68 de 68 con limpieza selectiva; respaldo y ensayo de restauración en la nube correctos ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 10.1; sección B).
  - **Reparación RT, especificación** (17/11): DEC-RT-01 a 07 y BR-REP-050 en `rt-rma-app` `spec/reparacion-rt` `168618a` (publicada; `business/` sincronizado en `fd434ef`); diseño en [`reparacion-rt-discovery.md`](reparacion-rt-discovery.md). La etapa 1 ya no espera al bloque C.
  - **Reparación RT, etapa 1, en local** (19/11, `feat/reparacion-rt-etapa1`, commits locales, sin push ni despliegue): copia de consulta de los Productos de Gestión RT en reparación en PostgreSQL (migración `20261119000100`, `rma.producto_rt`) sobre el motor del bloque C, sincronización a pedido de Administración, API `/api/rt-products` y pantalla Reparación RT con búsqueda, filtros, ficha y coincidencias sugeridas (nunca vínculos); solo las 13 columnas permitidas, nunca `producto_passcode` ([`reparacion-rt-discovery.md`](reparacion-rt-discovery.md), sección 10; sección B).
  - **Configuración v2, en local** (20/11, `feat/configuracion-v2` sobre `feat/reparacion-rt-etapa1`, commits locales, sin push ni despliegue): CFG-01 a CFG-08. Códigos automáticos en la base, seguros ante concurrencia. Permisos operativos configurables, con precios aparte y Compras por acción. Matriz de permisos de todas las rutas. Configuración por funcionalidad con altas en ventana. Garantías con solo los plazos con y sin check-in. Sin plazo de retiro en pantalla y solo dos plantillas de WhatsApp visibles. Dos migraciones aditivas ([`configuracion-discovery.md`](configuracion-discovery.md), sección 12; sección B).
  - **Reparación RT etapa 1 + Configuración v2 en UAT** (20/11): `mvp-v2` en `0b63047` con CI en verde; las tres migraciones en São Paulo (42 migraciones, 72 tablas); Cloud Run `00042-suw` y Vercel `dpl_5deKVVEvDFx1Ez5qG819BDYYTMgK`. Reparación RT lee, con autorización del usuario, una copia de la tabla Producto real (104 productos en reparación, solo las 13 columnas permitidas); E2E Reparación RT 26 de 26 y 1 de 1 tras el escalado a cero, Configuración v2 128 de 128, UX 47 de 47, V1.4 67 de 67 e integral 68 de 68 con limpieza selectiva; respaldo y ensayo de restauración correctos. **UAT OPERATIVO** ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 12.1; sección B).
  - **Ajustes funcionales del feedback de UAT, iteraciones 1 y 2 en local** (23/11, `feat/ajustes-funcionales-uat`, commits locales, sin push ni despliegue): BF-01, 02, 04 a 09, 12, 14, 15 y 17 a 20 en ocho bloques, con DEC-AJ-01 a 14 implementadas y `business/` sincronizado con `rt-rma-app` `2e93e9b`; nueve migraciones aditivas, solo locales (sección B).
  - **Ajustes funcionales, iteración 3 en local** (25/11, misma rama, commits locales, sin push ni despliegue): VAL-01 a VAL-11 con DEC-AJ-15 a 22 implementadas (identificador provisional del equipo, Orden nueva que abre su detalle, barra de la Orden, Recepción agrega trabajos, Equipos RT con Orden vinculada, Compras, Configuración con permisos por operación y eliminación segura) y `business/` sincronizado con `rt-rma-app` `0a9630d`; cuatro migraciones aditivas más, solo locales (sección B).
  - **Correcciones prioritarias VAL-12 a VAL-16 en local** (25/11, misma rama, commits locales, sin push ni despliegue): DEC-AJ-23 a 25 implementadas. En Cliente Externo el trabajo que agrega Recepción queda autorizado al agregarlo y el del Taller espera la autorización de Recepción; Recepción finaliza la definición también en revisión técnica; Nueva Orden no se cierra por accidente; la garantía una vez en el menú; «+ Descuento» en Cobros. `business/` sincronizado con `rt-rma-app` `677a2db`; una migración aditiva más, solo local, ya aplicada a `rma_validacion` (sección B).
  - **Flujo de ingreso VAL-17 y VAL-18 en local** (25/11, misma rama, commits locales, sin push ni despliegue): DEC-AJ-26 y 27 implementadas. «Finalizar la definición» es el botón principal de la Orden y, en Cliente Externo, en una sola operación emite el comprobante de ingreso (versión nueva si ya había uno) y deja la Orden en la cola; sin migración; `business/` sincronizado con `rt-rma-app` `403666a` (sección B).
  - **Alta sin trabajos VAL-19 a VAL-21 en local** (26/11, misma rama, commits locales, sin push ni despliegue): DEC-AJ-28 a 30 implementadas. «Buscar datos» completa el formulario; la Orden nueva de Cliente Externo se crea sin trabajos, recibe el equipo con el comprobante de recepción y queda «Requiere agregar trabajos», a cargo de Recepción; la revisión técnica solo se solicita. Sin migración; `business/` sincronizado con `rt-rma-app` `0a593ea` (sección B).
  - **Catálogo de reparaciones Tipo → Variante → Modelo en local** (27/11, misma rama, commits locales, sin push ni despliegue): DEC-AJ-31 a 34 implementadas. Cuatro tablas nuevas y dos columnas en `tipo_reparacion`; compatibilidad por Tipo + Variante + Modelo; carga inicial reproducible con validación, vista previa e idempotencia; Configuración › Tipos de reparación por Tipo; «+ Trabajo» solo con lo compatible. Una migración aditiva, aplicada solo a `rma_validacion`, sin cargar el catálogo. `business/` sincronizado con `rt-rma-app` `6e423e1` ([`catalogo-reparaciones.md`](catalogo-reparaciones.md); sección B).
  - **Cierre de bloqueantes de UAT 1** (27/11, misma rama, commits locales, sin push ni despliegue): carga del catálogo aplicada en `rma_validacion` (TR-003 y TR-004 reutilizados, 379 compatibilidades); E2E adaptados; ensayo del despliegue de UAT 1, 49 de 49; candidata `uat1-rc1` (sección B).
  - **Ajustes del UAT, entrega 1** (09/12, `feat/uat-ajustes-e1`): REQ001, 003, 005, 010 y 011 ([`pendientes-producto.md`](pendientes-producto.md), P-41). Aprobada por el PO el 09/12, con precisiones. Decisiones DEC-AJ-75 a 79 en `rt-rma-app` `spec/uat-ajustes-e1` `31c3215`; `business/` sincronizado. Migración aditiva `20261209000100`. PR hacia `mvp-v2`. Integrada en `mvp-v2` (`099cccf`, PR #2) y **publicada en el UAT el 09/12/2026**: backend `rt-rma-uat-api-00060-naw`, frontend `dpl_Hc3Pqti9YDJ5Sushx3yEZNhpGcVc` y la migración `20261209000100` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 26.7). Vuelta atrás: `00057-jiy` y `dpl_9gVosAxJgzUTQY6mYfUpmwiHSnLx`. Próximo paso: la validación funcional del PO en el UAT.
  - **Ajustes del UAT, entrega 1.1** (09/12, `feat/uat-ajustes-e1-1`): REQ001.1 (anular en un paso, con el cliente y «Cliente confirma y luego cancela» predeterminados), REQ005.1 («Editar datos del equipo» hasta la entrega) y REQ010.1 («Ver solicitud» en Compras) ([`pendientes-producto.md`](pendientes-producto.md), P-41). Aprobada por el PO el 09/12. Decisiones DEC-AJ-80 a 82 en `rt-rma-app` `spec/uat-ajustes-e1` `956a343`; `business/` sincronizado. Migración aditiva `20261209000200`. Integrada en `mvp-v2` (`8489afe`, PR #3) y **publicada en el UAT el 09/12/2026**: backend `rt-rma-uat-api-00063-luk`, frontend `dpl_6qERHJ499XagyK33jeqcPk8NBbeT` y la migración `20261209000200` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 27.6). Vuelta atrás: `00060-naw` y `dpl_Hc3Pqti9YDJ5Sushx3yEZNhpGcVc`. Próximo paso: la validación funcional del PO en el UAT; P-41 sigue pendiente de su aprobación.
  - **Ajustes del UAT, entrega 2** (09/12, `feat/uat-ajustes-e2`, desde `mvp-v2` `07c674d`): aprobada por el PO el 10/12/2026. Integrada en `mvp-v2` (PR #4, `01ef33f`, y PR #5, `be714f5`) y **publicada en el UAT el 10/12/2026**: backend `rt-rma-uat-api-00067-keg`, frontend `dpl_9cwtNKfeKF6GPrRqiXVbnSd6j9oW`, la migración `20261210000100` y el secreto `rma-uat-pin-clave` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 28.7). Vuelta atrás: `00063-luk` y `dpl_6qERHJ499XagyK33jeqcPk8NBbeT`.
    - D5/REQ007: alta en una sola pantalla con reparaciones, precio y garantía editables con motivo, check-in, PIN, seña y resumen. `POST /api/orders` con `ingreso_completo`, en una sola transacción.
    - D7/REQ004: la Orden de Recepción es el documento principal (formato `orden-recepcion-1`, con firmas). El comprobante de autorización ya no se emite; los históricos se conservan y no figuran en Documentos.
    - D8/REQ002: PIN opcional, cifrado (AES-GCM), fuera de documentos e historial. Lo gestionan Recepción, Técnico, Coordinación y Administración (DEC-AJ-85 modificada el 10/12). Se borra al entregar, al devolver y con «Equipo no recibido».
    - D9/REQ006: repuestos fuera de la parametrización, con advertencia y motivo si son incompatibles.
    - D6: solo análisis, sin implementar.
    - Decisiones DEC-AJ-83 a 86 en `rt-rma-app` `spec/uat-ajustes-e2` (`e311040` y `7fd1580`); `business/` sincronizado.
    - Migración aditiva `20261210000100`.
    - La clave del PIN: el secreto `rma-uat-pin-clave`, versión 1, montado como `RMA_PIN_CLAVE` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 28.5).
    - Pruebas: la suite `tests/postgres` completa en aislamiento, 903 pasadas. Ensayo local de compatibilidad con la versión anterior (`07c674d`): compatible; con la versión anterior el PIN no se borra al entregar o devolver, y la nueva lo oculta y lo limpia con un script ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 28.3 y 28.4).
    - Riesgos residuales: [`pendientes-producto.md`](pendientes-producto.md), P-42.
    - Próximo paso: la validación funcional del PO en el UAT, con el recorrido de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 28.8. P-42 sigue pendiente de su aprobación.
  - **REQ012, el Técnico en Equipos RT** (10/12, `feat/uat-req012-rt-tecnico`, desde `mvp-v2` `69f1353`). Aprobado por el PO el 10/12/2026 y su implementación el 11/12/2026; ampliado el 11/12/2026 para que la Orden RT entre sola a la cola con prioridad 4 al habilitarse, sin dar `PRIORIDAD_DEFINIR` al Técnico ([`pendientes-producto.md`](pendientes-producto.md), P-43). Integrado en `mvp-v2` (`e7a399c`, PR #7) y **publicado en el UAT el 12/12/2026: pendiente de aprobación funcional del PO.**
    - Permiso nuevo `ORDEN_RT_CREAR` (Recepción y Técnico); `ORDEN_CREAR` queda solo para clientes externos.
    - El Técnico consulta Equipos RT y define los trabajos de las Órdenes RT en el ingreso.
    - Bandeja `DEFINICION_RT`.
    - Migración `20261211000100`: copia la configuración vigente de `ORDEN_CREAR` y suma al Técnico.
    - La Orden RT entra sola a la cola con prioridad 4 al habilitarse; las Órdenes RT ya habilitadas antes del despliegue no se encolaron.
    - Decisión DEC-AJ-87 en `rt-rma-app` `spec/uat-req012` `44aa3ba`, publicada; `business/` sincronizado.
    - UAT: backend `rt-rma-uat-api-00071-wow` (`e7a399c`), frontend `dpl_GsgCjdwTxgP2f5xAB1CfadF77jaw`, 71 migraciones; respaldos `uat/20261212T182340Z` (previo al corte) y `uat/20261212T182632Z` (posterior), con sus ensayos OK. Vuelta atrás a `00067-keg` y `dpl_9cwtNKfeKF6GPrRqiXVbnSd6j9oW` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 29.3 y 29.6).
    - Próximo paso: la validación funcional del PO en el UAT, con el recorrido de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 29.7. P-43 sigue pendiente de su aprobación.
  - **REQ021, el Técnico sincroniza Equipos RT** (12/12). **Configurado en UAT el 12/12/2026, pendiente de validación funcional del PO** ([`pendientes-producto.md`](pendientes-producto.md), P-44). Administración incorpora al Técnico a `PRODUCTOS_RT_SINCRONIZAR` desde Roles y permisos; sin cambios de código, de los predeterminados ni despliegue. Decisión: DEC-RT-05 ampliada en `rt-rma-app` `spec/uat-req021` `a0f8d17`, publicada; `business/` sincronizado. La consolidación de REQ001 a REQ021 queda para el próximo discovery.
  - **Discovery de los requerimientos nuevos de Recepción** (12/12): aprobado por el PO el 12/12/2026, con la agrupación en entregas. El registro maestro [`registro-maestro-requerimientos.md`](registro-maestro-requerimientos.md) es la fuente central de seguimiento de REQ001 a REQ021. Detalle y decisiones: [`recepcion-discovery.md`](recepcion-discovery.md) (D-1 a D-22) y [`garantias-discovery.md`](garantias-discovery.md) (D-G1 a D-G22).
    - Entrega 0, por configuración: REQ018 queda resuelto, falta confirmar con Recepción qué operación le falla; en REQ019, el PO da `CATEGORIA_INSUMO_CREAR` a Recepción desde la aplicación.
    - Entregas 3 (REQ017, REQ020 y REQ007.5), 4 (REQ015 y REQ007.3, garantías) y 5 (REQ022, dashboard): integradas en `mvp-v2` (`ab14c1d`) y publicadas en el UAT el 17/12/2026, ver abajo.
  - **Entregas 1 y 2 de Recepción** (13/12, `feat/uat-recepcion-e1e2`, desde `mvp-v2` `d8d39fb`). Aprobadas por el PO el 12 y el 13/12/2026. Integradas en `mvp-v2` (`d0073d0`, PR #8) y **publicadas en el UAT el 14/12/2026: pendientes de aprobación funcional del PO.**
    - Entrega 1 (P-45, commit `7a2dc24`, solo frontend): campos del cliente y del equipo reordenados, sin seña en el alta, PIN visible dentro de la Orden y al cargarlo, y «Enviar WhatsApp» con el mensaje aprobado desde la Orden de Recepción.
    - Entrega 2 (P-46, commit `cae7349`): buscador interno «Buscar cliente o equipo» por DNI, nombre o IMEI (`GET /api/clients/search`), separado de «Consultar datos por DNI», con aviso informativo de Orden abierta del mismo equipo.
    - Sin migraciones. Decisiones DEC-AJ-88 y 89 y DEC-AJ-85 modificada en `rt-rma-app` `spec/uat-recepcion-e1e2` `b5fe0f7`, publicada; `business/` sincronizado.
    - Pruebas: frontend 637 de 637; backend 2838 pasan y 29 se omiten; `tests/postgres` completa, 918 pasan. Rendimiento del buscador medido en local ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-37).
    - UAT: backend `rt-rma-uat-api-00074-pol` (`d0073d0`), frontend `dpl_4nfuUWXTbimkouKaiocmrwwkju9C`, 71 migraciones; permisos del buscador verificados con las cuatro cuentas (solo lectura); respaldos `uat/20261214T212623Z` (previo al corte) y `uat/20261214T212926Z` (posterior), con sus ensayos OK. Vuelta atrás a `00071-wow` y `dpl_GsgCjdwTxgP2f5xAB1CfadF77jaw` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 30.3 y 30.6).
    - Próximo paso: la validación funcional del PO en el UAT, con el recorrido de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 30.7. P-45 y P-46 siguen pendientes de su aprobación.
  - **Entrega 3 de Recepción** (15/12, `feat/recepcion-e3`, desde `mvp-v2` `058b67a`, igual a `origin/mvp-v2`). Alcance aprobado por el PO el 15/12/2026, con precisiones. **Integrada en `mvp-v2` (PR #9) y publicada en el UAT el 17/12/2026, junto con las Entregas 3, 4 y 5 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 34.7): pendiente de la validación funcional del PO.** ([`pendientes-producto.md`](pendientes-producto.md), P-47; [`registro-maestro-requerimientos.md`](registro-maestro-requerimientos.md)).
    - REQ020 (`2ca80ad`): vista global de movimientos (producto, tipo, usuario y período en días de Córdoba) y auditoría del catálogo (`GET /api/inventory/catalog-changes`), cada entidad con su permiso de consulta y el «Precio de venta» con `INSUMO_CONSULTAR`; sin costos de compra. La consulta carga solo las Órdenes con movimientos en el período: con 3.600 Órdenes, 30 días en 0,8 s (antes 7,7 s); sin período, 8,5 s ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-38). Sin índices ni migraciones.
    - REQ007.5 (`26108c4`): Nueva Orden con «Cliente externo» predeterminado (solo frontend).
    - REQ017 (`fbc2e29`): corrección de falla, estado físico y observaciones hasta la entrega, con motivo y versión anterior (`PUT /api/orders/{id}/reception/correction`); aviso de Orden de Recepción desactualizada por evidencia registrada, también por el IMEI real, sin modificar el documento ni obligar a reemitir. Migración `20261215000100` (solo la función del trigger `rma.recepcion_decidida_no_cambia`).
    - REQ018 y REQ019: por configuración, sin desarrollo.
    - Decisiones DEC-AJ-90 a 92 en `rt-rma-app` `spec/recepcion-e3` `e98d166`, publicada; `business/` sincronizado desde ese commit.
    - Pruebas sobre la versión definitiva: backend 2886 pasan y 919 se omiten; `tests/postgres` completa, 923 pasan; frontend 651 de 651 y TypeScript sin errores; `ruff` sin observaciones. Validación visual local con datos ficticios (capturas fuera del repositorio).
    - Migración, despliegue y vuelta atrás preparados, sin ejecutar: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 31.
    - Próximo paso: la validación funcional del PO en el UAT (ver la Entrega 5).
  - **Entrega 4 de Recepción, garantía única por Orden y check-in OK / NO OK** (15/12, `feat/garantias-e4`, worktree `rt-rma-mvp-e4`). **Integrada en `mvp-v2` (PR #10) y publicada en el UAT el 17/12/2026, junto con las Entregas 3, 4 y 5 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 34.7): pendiente de la validación funcional del PO.** ([`pendientes-producto.md`](pendientes-producto.md), P-48; decisiones D-G1 a D-G22 de [`garantias-discovery.md`](garantias-discovery.md) y propuesta [`garantias-propuesta-entrega4.md`](garantias-propuesta-entrega4.md)).
    - Garantía de la Orden según el check-in (OK 90 días, NO OK 30, parámetros configurables), pendiente hasta registrarlo, corregible hasta la entrega con motivo, ajuste manual con `GARANTIA_AJUSTAR` (0 a 730 días) y corre desde la entrega. Órdenes RT con 0 días; Órdenes RMA conservan el vencimiento original. Las Órdenes existentes siguen con la garantía por trabajo.
    - Migración aditiva `20261216000100_req015_garantia_orden.sql` ([`postgresql/diseno-fisico.md`](postgresql/diseno-fisico.md)); compatible con el backend anterior.
    - Al desplegar, desde la aplicación: publicar los Términos v3 ([`terminos-condiciones-v3-propuesta.md`](terminos-condiciones-v3-propuesta.md)) y dar `GARANTIA_AJUSTAR` a Administración desde Permisos ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 32).
    - Decisiones DEC-AJ-93 y 94 en `rt-rma-app` `spec/garantias-e4` (`d7c89c4`, local, sin publicar).
    - Correcciones de la revisión independiente (16/12/2026, aprobadas por el PO): M1 (check-in de un frontend anterior sin causa), M2 (sin ajuste en Equipos RT; en la Garantía RMA el ajuste manual es la única extensión), M3 (copia para el backend anterior con ajuste), M4 (vuelta atrás y nuevo despliegue: reconciliación y entrega nunca a definir) y B1 a B6. Procedimiento y ensayo en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 32.3.
    - Decisiones del PO del 16/12/2026 sobre la revisión del cierre: códigos de respuesta en el check-in y los ajustes de garantía (409 regla o estado, 422 datos inválidos o incompletos, 403 sin permiso, 404 inexistente) y resultado del check-in obligatorio en las Órdenes nuevas, con la regla de vuelta atrás de DEC-AJ-94 (5). Detalle en P-48 y en la sección 32.3 de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md).
    - Revisión independiente de las pruebas modificadas (16/12/2026): sin controles eliminados; se repuso la cobertura del modelo nuevo para las pruebas que habían pasado al modelo por trabajo (`test_garantia_orden_cobertura.py` y recorridos con los dos modelos).
    - Integrada en el orden E3 → E4 → E5; resultados de las pruebas de la integración en la Entrega 5. Términos v3 publicados y `GARANTIA_AJUSTAR` para Administración, desde la aplicación.
  - **Entrega 5, dashboard operativo de Reportes (REQ022)** (15/12, `feat/reportes-e5`, worktree `rt-rma-mvp-e5`, reubicada sobre la Entrega 4). Aprobada por el PO el 15/12/2026 (D-E5-01 a 15). **Integrada en `mvp-v2` (PR #11) y publicada en el UAT el 17/12/2026, junto con las Entregas 3, 4 y 5 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 34.7): pendiente de la validación funcional del PO.** ([`pendientes-producto.md`](pendientes-producto.md), P-49). `REPORTES_CONSULTAR` para Coordinación RMA, Administración y Recepción (D-E5-12 modificada por el PO el 17/12/2026; DEC-AJ-95 en `rt-rma-app` `a0c4647`, `business/` sincronizado desde ese commit).
    - Reportes con las pestañas Operativo (el dashboard) y Detalle (las tablas de siempre). Seis endpoints de solo lectura bajo `/api/reports/dashboard`, con `REPORTES_CONSULTAR`; agregación en PostgreSQL y cada número con su drill-down al histórico, de la misma definición.
    - Sin migraciones ni permisos nuevos. Qué mide cada número: [`reportes-diccionario-indicadores.md`](reportes-diccionario-indicadores.md). Rendimiento medido en local: [`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-45.
    - Decisión DEC-AJ-95 en `rt-rma-app` `spec/reportes-e5` (`35346ac`, local, sobre `spec/garantias-e4`); `business/` sincronizado desde ese commit, que reúne DEC-AJ-90 a 95.
    - P-50 (REQ007.6, precio no obligatorio en Nueva Orden) quedó fuera de esta iteración; se desarrolló después (ver la entrada siguiente).
    - **Integración preparada en local (16/12/2026):** `feat/recepcion-e3` → `feat/garantias-e4` → `feat/reportes-e5`, cada rama sobre la anterior, con el ajuste de integración de E3 y E4 en la Entrega 4. Pruebas sobre la versión final: backend sin PostgreSQL 2953 pasan y 29 omitidas (sobre `afd5252`, antes del último ajuste de pruebas de PostgreSQL, que no toca esas pruebas); `tests/postgres` completa 940/940 sobre la versión final, sin omitidas (una primera corrida detectó tres pruebas de PostgreSQL sin adaptar al resultado obligatorio del check-in, corregidas en la Entrega 4 sin quitar controles: P-48); frontend 671/671, `tsc` y build sin errores; `ruff` sin observaciones; `npm run validate:all` sin errores; ensayo de vuelta atrás y nuevo despliegue con el código real del backend anterior: 120 verificaciones, 119 OK, y la restante es el rechazo esperado de una Orden cerrada (sección 34.5).
    - **UAT (17/12/2026):** backend `rt-rma-uat-api-00077-tuz` (`ab14c1d`), frontend `dpl_Hgx9B5bcKHo53MzZd2YLxp66hLBa`, 73 migraciones y 92 tablas; huellas de los datos iguales a la línea base (salvo los Términos v3) e integridad vacía; respaldos `uat/20261216T232718Z` (previo) y `uat/20261217T002906Z` (posterior), con sus ensayos OK. Vuelta atrás a `00074-pol` y `dpl_4nfuUWXTbimkouKaiocmrwwkju9C` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 34.4 y 34.7).
    - Próximo paso: la validación funcional del PO en el UAT de las Entregas 3, 4 y 5 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 33.5 y 34.3, paso 12). P-47, P-48 y P-49 quedan pendientes de su aprobación.
  - **P-50, REQ007.6: precio no obligatorio en Nueva Orden** (16 y 17/12, `feat/p50-precio-pendiente` desde `mvp-v2` `3dba549`, worktree `rt-rma-mvp-p50`). Aprobada por el PO en tres revisiones: implementación, revisión funcional y validaciones finales del 17/12/2026. **Commiteada en local, sin push, integración, migración remota ni despliegue** ([`pendientes-producto.md`](pendientes-producto.md), P-50; [`registro-maestro-requerimientos.md`](registro-maestro-requerimientos.md)).
    - El ingreso no exige precio: la Orden se crea y la Orden de Recepción se emite con «Precio pendiente de definición», nunca $0, y total estimado parcial. «Otros» también puede ingresar sin precio.
    - DEC-AJ-97 (17/12, resolvía P-19): un trabajo que se incorporaba sin precio, al definirse quedaba pendiente de la autorización del cliente. **Reemplazada el 20/12 por DEC-AJ-98** (ver más abajo).
    - Consistencia financiera: `SALDO_PARCIAL_CERO`; una Orden con trabajos vigentes de precio pendiente no figura pagada ni saldada, no tiene cierre financiero y no llega a la entrega. Los recorridos de cancelación, desistimiento y devolución no cambian.
    - Migración `20261217000100` (la 74): solo la vista `v_orden_saldo` y dos comentarios, sin datos; aplicada en PostgreSQL local. Procedimiento y vuelta atrás: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 35.
    - Especificación: DEC-AJ-96 y DEC-AJ-97 en `rt-rma-app` `spec/p50-precio-pendiente` `13b9e4f` (local, sin publicar); `business/` sincronizado desde ese commit.
    - Pruebas sobre la versión definitiva, con el entorno completo (con `pdfplumber`):
      - backend sin PostgreSQL: 2992 pasan y 29 omitidas, las mismas de la base (`test_contrato_ordenes.py`, sin `RMA_TEST_DATABASE_URL`);
      - `tests/postgres` completa: 945 pasan y 1 falla, sin omitidas. La falla es la intermitente conocida del pool de conexiones ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-28): también falla 2 de 6 veces con la base `3dba549` y no la toca P-50;
      - frontend 690/690, con `tsc` y build sin errores; `ruff` sin observaciones; `npm run validate:all` sin errores.
    - Base `3dba549`: 2953 y 29 omitidas, 940 de PostgreSQL y 671 de frontend. La diferencia son las pruebas nuevas; no se quitó ni se desactivó ninguna (comparación con `--collect-only`). Las expectativas cambiadas por decisión del PO: «Otros» sin precio (backend y frontend) y el trabajo de Recepción sin precio de VAL-15 (DEC-AJ-97).
    - Publicadas después las dos ramas: PR #13 en `rt-rma-mvp` (base `mvp-v2`, cabeza `c5fbeaa`, CI verde), sin integrar.
    - **Revisión del PO del 20/12/2026, DEC-AJ-98 (`57870ba`, integrado en `mvp-v2`):** la autorización del cliente deja de ser una etapa bloqueante. El PO modifica su decisión del 17/12 (DEC-AJ-97).
      - Reglas: todo trabajo con precio queda autorizado al definirse, lo agregue Recepción o el Taller y en cualquier momento. El trabajo sin precio queda «Precio pendiente de definición» y se autoriza al definirse el precio, sin otra autorización del cliente.
      - Implementación: regla única parametrizada en la política del origen (`autoriza_trabajos_al_definirse`), origen nuevo `AUTOMATICA` y situación y etapa «Precio pendiente de definición».
      - Migración `20261220000100_p50_autorizacion_automatica.sql`, sin aplicar: amplía los `CHECK` de `rma.decision_cliente`.
      - Las Órdenes anteriores que esperan la decisión del cliente conservan su circuito hasta que se modifica, redefine o determina el precio del trabajo, que lo autoriza (confirmado por el PO el 21/12). El PO aprobó regularizarlas con REQ023 (opción B, **sin ejecutar**). Un trabajo sin precio ya no se rechaza como decisión del cliente: se cancela; la cancelación y el desistimiento no cambian ([`pendientes-producto.md`](pendientes-producto.md), P-50).
      - Detalle: [`pendientes-producto.md`](pendientes-producto.md), P-50, «Revisión del PO del 20/12/2026»; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 35.
      - Especificación: DEC-AJ-98 en `rt-rma-app-p50` `spec/p50-precio-pendiente` `60d3411` (publicada); `business/` sincronizado desde ese commit en `bcea4f1`.
    - **Cierre funcional (20 y 21/12/2026, commit local `57870ba`):** regularización idempotente de las Órdenes anteriores (opción B, **sin ejecutar**), leyenda de la Orden de Recepción con el texto aprobado por el PO el 21/12, bandeja y etapa de transición que se retiran vacías, y la contingencia `RMA_AUTORIZACION_AUTOMATICA` ([`pendientes-producto.md`](pendientes-producto.md), P-50, «Cierre conjunto implementado»).
    - Próximo paso: el cierre conjunto con P-51 (ver la entrada siguiente).
  - **P-51, REQ023: edición de Órdenes entregadas con override administrativo** (20/12, worktree `rt-rma-mvp-p50`, sobre `feat/p50-precio-pendiente`). Discovery aprobado por el PO el 20/12 con las 15 decisiones de DEC-AJ-99. **Aprobada funcionalmente por el PO el 21/12 con controles de cierre, resueltos. Integrada en `mvp-v2` el 24/12/2026 (`0456be1`, PR #13), sin migración remota ni despliegue** ([`pendientes-producto.md`](pendientes-producto.md), P-51).
    - Funcionalidad: «Editar Orden entregada» para Administración y Recepción (permiso `ORDEN_ENTREGADA_EDITAR`): cliente y equipo, ingreso y check-in, trabajos (registrar realizado, anular, corregir ejecución, repuestos), pagos, devoluciones y ajustes comerciales, garantía, corrección de la entrega con fecha efectiva y reemisión de documentos. Vista previa, motivo opcional, una transacción, idempotencia y control de concurrencia (409). La Orden sigue ENTREGADA.
    - Diseño: override contextual centralizado (`services/edicion_administrativa.py`) sobre los servicios existentes; comando compuesto (`application/edicion_administrativa.py`); detalle de los cambios en JSONB.
    - Migraciones aditivas `20261221000100`, `000200` y `000300` (de 92 a 94 tablas), aplicadas solo en PostgreSQL local ([`postgresql/diseno-fisico.md`](postgresql/diseno-fisico.md)). Publicación en dos etapas, contingencia y vuelta atrás: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 36.
    - Especificación: DEC-AJ-99 en `rt-rma-app-p50` `spec/p50-precio-pendiente` `60d3411` (publicada); `business/` sincronizado en `bcea4f1`.
    - Controles de cierre del PO del 21/12 (P-51, «Controles de cierre»): permisos probados por API en PostgreSQL; I-03 con stock no negativo y lotes, con los servicios y componentes de lotes existentes; corrección de ejecución que conserva la original y expone el dato vigente; fecha de cierre de los reportes con las fechas registradas y efectivas, equivalente en JSON y PostgreSQL; auditoría sin el PIN ni secretos; recorrido real en el navegador del comprobante y de WhatsApp, sin enviar mensajes.
    - Pruebas finales, sobre el código de `57870ba` (21 a 24/12/2026):
      - backend sin PostgreSQL: 3054 pasan y 29 omitidas (las de siempre), sin fallas;
      - `tests/postgres` completa: 966 pasan, sin fallas ni omitidas (P-50 cerraba con 945 y la base `3dba549` con 940);
      - frontend 708/708, `tsc` y build sin errores; `ruff` sin observaciones; `npm run validate:all` y `validate:v1.4` sin errores;
      - ensayo local de contingencia y vuelta atrás con datos nuevos ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 36.5): el código desplegado `ab14c1d` **no** lee las Órdenes con los valores nuevos; la revisión de contingencia (imagen nueva con los interruptores apagados) lee y opera, y el redespliegue conserva todos los registros;
      - migraciones: aplicadas y reaplicadas sobre una base nueva, con la huella del esquema igual y sin constraints sin validar;
      - vuelta atrás: el backend `3dba549` sobre el esquema con las cinco migraciones nuevas, 116/116 en las pruebas PG de Órdenes, entrega, finanzas, movimientos y garantía;
      - revisión independiente sin hallazgos graves; los 12 hallazgos se resolvieron (P-51, «Revisión independiente»).
    - **P2-47 (revisión del PO del 24/12/2026):** un repuesto registrado por una edición se devuelve en otra con la devolución de siempre (DEC-MI-10), también con lote; la pantalla de edición suma «Devolver un repuesto al stock» ([`pendientes-producto.md`](pendientes-producto.md), P-51, «Controles de cierre»).
    - Totales: 78 migraciones (5 nuevas desde el UAT: `20261217000100`, `20261220000100`, `20261221000100`, `000200` y `000300`) y 94 tablas.
    - **Integración (24/12/2026):** PR #13 integrado en `mvp-v2` por avance rápido (`3dba549..0456be1`), con P2-47 (`0456be1`) y el CI en verde en el PR y sobre `mvp-v2`. Ensayo de contingencia repetido sobre `0456be1`, con la devolución de consumos por corrección y la conservación del inventario ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 36.5.1). Pendiente aparte: P-52 (indicador de consumo por insumo del reporte operativo).
    - **Despliegue suspendido (26/12/2026):** la ventana empezó con dos lecturas de preflight. La segunda detectó tres Órdenes reales creadas esa mañana (la última, 3 minutos antes), y el despliegue se detuvo antes del respaldo previo. No se aplicaron migraciones ni se modificó el UAT. El PO decidió sumar REQ024 a REQ027 y hacer un despliegue conjunto, con nueva línea base, respaldo y ventana.
    - Próximo paso: el despliegue conjunto con P-53, P-54 y P-56 (P-55 postergado), con el procedimiento de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 37. La regularización de las Órdenes reales sigue sin ejecutar.
  - **Requerimientos de la reunión del 22/12: REQ024, REQ025 y REQ027 (P-53, P-54 y P-56) con cierre funcional y técnico aprobado por el PO el 30/12, en commits locales sin push; REQ026 (P-55) postergado** (28 a 30/12, worktree `rt-rma-mvp-pen`, rama local `feat/pen-reunion-2212` desde `mvp-v2` `bde134a`: `fe06e89` código, migraciones y pruebas, `be4d58e` `business/` sincronizado y el commit de documentación; spec en `rt-rma-app-pen`, rama local `spec/reunion-2212`, `626a96a`).
    - Implementado: el indicador «Es una garantía», también en el alta de Equipos RT (DEC-AJ-100, migración `20261228000100`). La reclasificación de Garantía RMA a Cliente Externo en la misma Orden, con la definición abierta o cerrada mientras no haya comenzado la ejecución (DEC-AJ-101, migración `20261228000200`, permiso `ORDEN_RECLASIFICAR`, interruptor `RMA_RECLASIFICACION`). El PIN en la impresión de la versión vigente del comprobante de ingreso, con aviso si no se puede recuperar (DEC-AJ-103, modifica DEC-AJ-85).
    - C-02 (DEC-AJ-93, punto 22): 180/30 para las Órdenes nuevas desde Configuración y regularización auditada de las abiertas (`scripts/regularizar_garantias.py`). **Ni el parámetro ni la regularización se aplicaron en ningún entorno remoto.**
    - Decisiones D1 a D5 del PO del 29/12 ([`reunion-2212-discovery.md`](reunion-2212-discovery.md), «Cierre técnico conjunto»).
    - Suites completas, revisión independiente, capturas locales y ensayo conjunto de contingencia: 80 migraciones y 95 tablas ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 37).
    - Correcciones finales del PO (30/12): la Orden reclasificada con la definición cerrada no queda disponible para ejecutar; el indicador en P-51 con `ORDEN_ENTREGADA_EDITAR`; las funciones trigger sin ejecución pública; avisos de cada limitación de la impresión del PIN; vuelta atrás a `00077-tuz` solo con los siete controles en 0 ([`reunion-2212-discovery.md`](reunion-2212-discovery.md), «Correcciones finales del cierre»).
    - C-01 queda como configuración del UAT, sin aplicar. P-52 queda fuera.
    - Próximo paso: con autorización del PO, publicar `spec/reunion-2212` en `rt-rma-app` y `feat/pen-reunion-2212`, abrir el PR hacia `mvp-v2` con el CI completo, integrar y, con otra autorización, el despliegue conjunto de la sección 37.
- **Falta:**
  - la validación manual en local de los ajustes funcionales: los ocho bloques ([`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 12), la iteración 3 (sección 13.8), las correcciones VAL-12 a VAL-16 (sección 14.8) el flujo de ingreso VAL-17 y VAL-18 (sección 15.5) y el alta sin trabajos VAL-19 a VAL-21 (sección 16.6); después, el QA integral con E2E y, con autorización, el despliegue en el UAT;
  - UAT 1 ([`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «RC6» y «RC5»): la configuración de usuarios y contraseñas (la clave secreta de Supabase en Secret Manager; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 13.4 y 13.5) y la inicialización limpia del UAT con `uat1-rc7`, que reemplaza la carga y la depuración ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.3), la pasada en el navegador y la adaptación de los E2E al catálogo CR; y los datos que faltan: el listado completo de módulos Multimarca, baterías y demás piezas Multimarca, precios, puntajes e insumos (P-23 a P-26);
  - conseguir la exportación de Ventas de ABI-43 (modelos que faltan en el catálogo técnico);
  - ABI-42: que Gestión RT indique qué columna (o tabla) de su catálogo es el Tipo de Equipo; con una columna `tp_*` alcanza con fijar `RMA_TIPO_EQUIPO_CAMPO` y sincronizar;
  - el UAT tiene 6 Órdenes de prueba creadas a mano (`OR-000001` a `OR-000006`, al 18/11); es solo de datos ficticios y su borrado o reinicio está autorizado cuando las pruebas lo requieran;
  - una pasada manual en un navegador real de las pantallas nuevas (P2-17), incluidas Reparación RT y Configuración por subsección ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 12, paso 9);
  - decidir cómo evitar IMEI completos en los registros de solicitudes (P1-18) y el tratamiento de los datos reales de Productos RT en el UAT (P1-19) ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md));
  - opcional: repetir `medir_api.py` (falló el inicio de sesión, HTTP 400, probablemente por la contraseña tipeada; solo mide tiempos);
  - integrar en `main` (P0-2).

**Para retomar el trabajo: [`CIERRE_CONSOLIDACION_TECNICA.md`](CIERRE_CONSOLIDACION_TECNICA.md)**: estado, pendientes con autorización y criterios para el desarrollo funcional. Corte y vuelta atrás: [`MIGRACION_SUPABASE_SAO_PAULO.md`](MIGRACION_SUPABASE_SAO_PAULO.md), sección 16. Entorno local: [`CHECKPOINT_UAT_OPTIMIZADO.md`](CHECKPOINT_UAT_OPTIMIZADO.md), sección 5. En otra computadora: [`CONTINUIDAD.md`](CONTINUIDAD.md).

## A. Estado general

**Objetivo.** Aplicación para gestionar el área de reparaciones de Rosario Tecno: el proceso de Órdenes de Reparación (`PROC-REP`), con trazabilidad desde el proceso de negocio hasta el código, los tests y el UAT.

**Arquitectura y tecnologías:**

| Parte | Contenido |
|---|---|
| `business/` | Fuente de verdad funcional, en YAML. Es una copia generada de `rt-rma-app` (baseline V1.4, aprobada en DC01); no se edita a mano ([sincronización](sincronizacion-funcional.md)) |
| Tooling de la raíz | Node y TypeScript: validaciones, diagramas Mermaid y visor HTML (`package.json`) |
| `app/backend/` | Python 3.11 o posterior, FastAPI y Pydantic v2. Capas `api → application → services → repositories ← storage` ([README](../app/backend/README.md)) |
| `app/frontend/` | React, TypeScript y Vite ([README](../app/frontend/README.md)) |
| `supabase/` | Esquema PostgreSQL para Supabase: migraciones, seeds y pruebas SQL ([README](../supabase/README.md)). 42 aplicadas en `db-rt-rma`, todas las del repositorio (São Paulo, `sa-east-1`): `20261119000100`, `20261120000100` y `20261120000200` (Reparación RT y Configuración v2, aditivas) el 20/11/2026; `20261117000100` y `20261117000200` (bloque C, aditivas) el 18/11/2026; `20261116000100` y `20261116000200` (iteración de UX de Recepción, aditivas) el 16/11/2026; antes, las 12 de la macroiteración integral ese mismo día. Oregón (`rt-rma-db`, vuelta atrás de la migración) queda en 20 |
| Persistencia en uso | UAT: PostgreSQL en Supabase (`RMA_PERSISTENCIA=postgres`). JSON sigue siendo el valor por defecto local |
| UAT publicado | Desde el 20/11/2026 a las 03:37 UTC, Reparación RT etapa 1 y Configuración v2, en Supabase São Paulo: backend en Cloud Run (`rt-rma-uat-api-00042-suw`, código `0b63047`, mínimo 0 instancias) y frontend en Vercel (`dpl_5deKVVEvDFx1Ez5qG819BDYYTMgK`). Vuelta atrás, juntos: `00039-sen` (`fd434ef`) y `dpl_Agpv37uP5wG8uXM3rsUaHQLLbpxB` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 12.1). Oregón sigue como vuelta atrás de la migración hasta el 25/11/2026 |

**Rama de trabajo:** `mvp-v2`, con Reparación RT etapa 1 y Configuración v2 integradas; `business/` de `rt-rma-app` `7fb75cd` (`spec/configuracion-v2`, publicada). Código desplegado en UAT: `0b63047`, desde el 20/11/2026; los commits posteriores son scripts de validación y documentación. `main` sin cambios. Integrar no publica: el UAT se despliega aparte ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md)).

**Últimos commits de código:** Configuración v2 (`1d59a83` a `0b63047`) y Reparación RT etapa 1 (`dc9bd3b` a `797aced`); antes, los del bloque C, de `084b4d1` a `56b2446` (catálogo de Ventas en PostgreSQL, C1 a C7 y sus QA); antes, `582d1bc` (rótulo del comprobante de autorización), `677dbb1` (E2E comercial y ensayo del despliegue), `3c96320` y `0a4c5ad` (ABI-44 y ABI-45, UX-03 y UX-04 revisadas) y los de la iteración de UX desde `b39daea`. Desplegado: `0b63047`, desde el 20/11/2026. Ver `git log`.

**Estado de desarrollo:**
- El MVP está en UAT sobre PostgreSQL, con autenticación real (Supabase Auth, usuario y contraseña), DC31 y la macroiteración integral, con datos ficticios: las Órdenes de prueba `OR-000001` a `OR-000006`, creadas a mano, y la copia del catálogo de Ventas (bloque C) ([`autenticacion.md`](autenticacion.md)). **Excepción desde el 20/11/2026, autorizada:** la copia de Reparación RT (`rma.producto_rt`) son Productos reales de Gestión RT en reparación (13 columnas, con IMEI; nunca `producto_passcode` ni precios); se tratan como datos operativos reales.
- El UAT corre sobre São Paulo desde el 11/11/2026 ([`MIGRACION_SUPABASE_SAO_PAULO.md`](MIGRACION_SUPABASE_SAO_PAULO.md), sección 16).
- La migración a PostgreSQL tiene E0 a E7 terminadas: Bloque A (E4 + E5) y Bloque B (E6 + E7, B1 a B6). La app corre localmente sobre PostgreSQL, con los datos persistentes entre reinicios.
- El frontend tiene el rediseño aprobado: sidebar, barra de acciones, modales y «Pendientes» (`fe655d7`).
- **Pendiente para la puesta en marcha:** el respaldo automático, paginación y sincronización automática del catálogo de Ventas. Lista priorizada en [`CHECKPOINT_UAT_OPTIMIZADO.md`](CHECKPOINT_UAT_OPTIMIZADO.md), sección 4.

**Funcionalidad:**

- **Implementado (con evidencia en el repositorio):**
  - los slices de los Scenarios `HP-REP-001`, `HP-REP-002` y `HP-REP-003`;
  - el multidetalle;
  - las variantes `EN_REVISION` (`VAR-REP-001/002`) y de ejecución interrumpida (`VAR-REP-003`);
  - las excepciones `EXC-REP-001` a `004`;
  - las reglas que cambiaron en la iteración 1 del UAT;
  - en la rama de la iteración funcional 1: `VAR-REP-038`, `039`, `041` y `042`, y DC06 ([`traceability/iteracion-1-v14.yaml`](../traceability/iteracion-1-v14.yaml));
  - en la macroiteración: `VAR-REP-019` y `VAR-REP-043`, evaluación técnica, reparaciones adicionales, configuración auditada y antecedentes del equipo ([`traceability/macro-v14.yaml`](../traceability/macro-v14.yaml)).

  Las specs de `mvp-v2` son las 009 a 019 de `specs/`. Los Scenarios tienen su grafo en `traceability/*.yaml`. Las reglas del UAT se describen en [`traceability/IMPLEMENTATION.md`](../traceability/IMPLEMENTATION.md).
- **Alcance real:** son slices, no Features completas. Las Features siguen en `draft` y ningún UAT está aprobado por negocio (constitución, principios IX y XI).
- **Pendiente:**
  - lo que V1.4 define y el producto no hace: [`traceability/discrepancias-baseline-v1.4.md`](../traceability/discrepancias-baseline-v1.4.md);
  - el backlog que dejó el UAT: [`pendientes-producto.md`](pendientes-producto.md).
- **Planificado:** la persistencia PostgreSQL (sección C).

**Aviso:** la introducción de alcance de `app/backend/README.md` y de `app/frontend/README.md` («solo `HP-REP-001`») es anterior a los slices de `mvp-v2`. Para el alcance implementado, mandan la trazabilidad y `specs/`.

## B. Últimos avances

### Conciliación de inventario con el PDF del recuento (02/12/2026): INTEGRADA EN `mvp-v2`; E5-A CERRADA EN EL UAT (REVISIÓN `conc` SIN TRÁFICO); E5-B.1 INTEGRADA, SIN EJECUCIÓN REMOTA

**Diseño y decisiones:**

- **Diseño:** aprobado, en [`ajuste-inventario-pdf-discovery.md`](ajuste-inventario-pdf-discovery.md).
- **Decisiones:** DEC-AJ-59 a 71 y ABI-57 a 61 cerradas, en `rt-rma-app` `spec/conciliacion-inventario` `5a8fd23`, publicada; `business/` sincronizado con ese commit.
- **Rama:** `feat/conciliacion-inventario`, sobre `feat/p37-matriz-precios` (`05f49f3`), en el worktree `rt-rma-mvp-conciliacion`.

**Etapa 1 (lector del PDF):**

- lector posicional con `pdfplumber`;
- verificado con el PDF real en local: 313 filas, 2106 unidades, 313 SKU, 10 páginas e igual a la tabla maestra de la carga inicial.

**Etapa 2 (motor y vista previa):**

- motor puro (universo, ausentes en cero, movimientos posteriores, carga inicial, excepciones, indicadores y huella);
- `POST /api/inventory/reconciliations/preview`, solo lectura;
- permiso `INVENTARIO_CONCILIAR`;
- migración `20261204000100` con cuatro tablas, **aplicada solo a bases locales descartables**.

**QA independiente:** 0 bloqueantes, 2 mayores y 4 menores, todos corregidos, y 6 observaciones (§16.4).

**Pruebas:**

- `ruff` sin errores;
- suite unitaria: 2564 passed, 29 skipped;
- `tests/postgres`: 753 passed y 1 falla intermitente ajena (`test_todas_las_conexiones_volvieron_al_pool`, que pasa 8 de 8 sola y pasó en la corrida anterior);
- `npm run validate:v1.4` en `rt-rma-app` en verde.

**Etapa 3 (aplicación, archivo y auditoría; DEC-AJ-68), §17 del diseño:**

- aplicación completa y atómica con confirmación de recuento completo, cerrojo de fila única, todos los productos bloqueados, plan y huella recalculados y libro verificado;
- snapshot completo independiente del catálogo; PDF original por huella en el almacenamiento existente, descarga verificada y auditada, limpieza de huérfanos sin ventana;
- historial, detalle, movimientos y exclusiones en el backend (sin pantallas);
- `CONC-0000`: caso de uso y herramienta solo para bases locales; no crea ni modifica movimientos; la referencia `INV-INICIAL-…` queda reservada y se cierra con cualquier conciliación;
- lector del PDF en un proceso aparte, con la estructura comprimida acotada antes de abrirlo y un lector a la vez;
- QA independiente: 0 bloqueantes, 2 mayores, 5 menores y 4 observaciones, **todos corregidos** (§17.9);
- pruebas: suite unitaria 2592 passed, 29 skipped; `tests/postgres` 800 passed; `validate:v1.4` en verde.

**Etapa 4 (pantalla e historial; DEC-AJ-69), §18 del diseño:**

- cierre de la etapa 3: el ajuste manual y el de la conciliación usan la misma regla, con una prueba de equivalencia;
- en Inventario: nueva conciliación desde el PDF, vista previa con los indicadores del backend, excepciones con su resolución, tabla de detalle con vistas rápidas, filtros y orden, confirmación, resultado, historial con el snapshot, los movimientos y la descarga, `CONC-0000` como carga inicial y exclusiones;
- validación en el navegador (local aislado, datos ficticios): 33 controles OK; `LECTOR_OCUPADO` y el error de almacenamiento, con respuestas simuladas;
- QA independiente: 1 bloqueante, 2 mayores, 8 menores y 4 observaciones; **corregidos**, salvo el enlace a los movimientos de un producto (no hay ruta) y la convención 409/403;
- pruebas: frontend 510 passed y build correcto; backend unitarias 2592 passed, 29 skipped; PostgreSQL de la conciliación en verde.

**E4.5, preparación e integración (DEC-AJ-70), §19 del diseño:**

- **F1:** cubierto con 10 pruebas permanentes; el flujo de la pantalla salió a `flujoConciliacion.ts`.
- **Lector en Linux** (imagen del backend en un contenedor de 512 MiB y 1 CPU): funcionan el proceso aparte y los topes de tiempo, memoria y CPU. El PDF real lleva al lector a 100 MB; uno de 50 páginas, a 189 MB (falta medir el margen en Cloud Run).
- **Rendimiento local:** con 1000 productos, la aplicación tarda 3,3 s con 33 consultas. No se extrapola al UAT; el protocolo de medición está en §19.4.
- **Bundle:** +49,8 kB (+6 %); el aviso de tamaño ya estaba en la base.
- **`RESPALDOS.md`:** sección 7 nueva. Exclusiones en un reinicio: opción A (DEC-AJ-71, más abajo).
- **Corregido:** el enum de auditoría sin `INVENTARIO_EXCLUSION`, que hubiera dado 500 en la auditoría de Configuración.
- **15 SKU pendientes:** listado para el PO, fuera del repositorio.
- **Fecha del recuento:** la del PDF (30/11 19:40:08) y la de la carga (01/12, alrededor de las 13:07) son firmes; la del conteo físico está sin confirmar.
- **Plan de commits e integración y plan de UAT en E5-A y E5-B:** §19.9 y §19.10.
- **Pruebas:** frontend 520 passed; backend unitarias 2592 passed, 29 skipped; `tests/postgres` 801 passed y 1 falla de P2-28, preexistente (falla también con el código base).

**Cierre de E4.5 (DEC-AJ-71), §20 del diseño:**

- **Exclusiones en el reinicio del UAT, opción A:** son operativas. El reinicio las vacía y las respalda junto con su auditoría, y la restauración las devuelve juntas; la limpieza del E2E borra las que creó el E2E. 3 pruebas sobre bases descartables con los scripts reales y 2 estáticas; con la clasificación anterior fallan 3.
- **Corregido (preexistente):** `02_restaurar.sql` no restauraba `descuento_recalculo`, `detalle_pieza` ni `importacion_precio` desde el 24/11, así que la vuelta atrás de cualquier reinicio fallaba entera. Nuevas en la deuda: P2-29, P2-30 y P2-31 (bundle).
- **Commits** en `feat/conciliacion-inventario`, publicada: `f566265` (diseño), `1c50651` (lector y motor), `4ebc9b8` (persistencia, aplicación, API, migración, scripts del reinicio y pruebas), `898f492` (pantalla), `0e64d35` (pruebas del QA) y el de esta documentación con la copia funcional.
- **Pruebas finales:** frontend 520 passed, TypeScript y build correctos; `ruff` sin errores; backend unitarias 2594 passed, 29 skipped; `tests/postgres` 804 passed y 1 falla de P2-28 (pasa 8 de 8 sola); `validate:all` en verde.
- **Integrada en `mvp-v2`** (02/12/2026, autorizada): avance rápido `77f01ee..505d9ea`, sin force push, con los 6 commits de la conciliación y los 33 de la base (P-35 a P-37, «Repuestos necesarios» por categoría, matriz de precios, importador del catálogo y saldos iniciales, herramientas de limpieza del UAT y su documentación). Árbol idéntico al validado; CI de `505d9ea` en verde.
- **Traspaso a producción:** [`TRASPASO_PRODUCCION_CONCILIACION.md`](TRASPASO_PRODUCCION_CONCILIACION.md). Los documentos de producción del otro *worktree* no se modificaron.
- **Especificación:** `rt-rma-app` `main` (`c79fea1`, 26/10) divergió de toda la línea de especificación desde el 11/11 y su integración tiene 3 conflictos; no se integró (decisión del PO pendiente). La referencia de `business/` es `spec/conciliacion-inventario` `5a8fd23`, publicada.
- **Sin cambios** en UAT ni producción: sin despliegues, migraciones remotas, datos ni recursos cloud; `CONC-0000` sin registrar.

- **Cierre documental** (02/12/2026, autorizado): `mvp-v2` avanzó a `d92dd86` (traspaso, estado y `AGENTS.md`), con avance rápido.
- **Referencia funcional oficial vigente:** `spec/conciliacion-inventario` `e4307da` (DEC-AJ-59 a 74), temporal. La reconciliación de `main` de `rt-rma-app` queda como tarea independiente (P2-32).
- **Runbook de E5-A:** [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24. Sin ejecutar. Bloqueantes B1 a B6. P2-29 y P2-30 no afectan E5-A.

- **Preparación técnica de E5-A** (02/12/2026; detalle en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24.6):
  - `mvp-v2` en `8a9d33e`;
  - B1 (herramienta de validación) y B2 (medición del lector) implementados y probados, **sin commit** hasta su revisión;
  - paso 1 en lectura: la base del UAT, completa (solo falta la migración `20261204000100`); Cloud Run, los buckets y Vercel pendientes de `gcloud auth login`;
  - B3: sin entorno aislado, porque el paso 8 pasa a E5-B;
  - perfil de uso en el diseño (§21);
  - deuda nueva: P2-33 (los INFO no llegan a Cloud Run).

- **B1, B2 y B7 aprobados e integrados** (03/12/2026). B7 mide la aplicación: la espera y la retención de los bloqueos, la transacción, los tramos y el resultado, siempre activo. El paso 1 de E5-A, completo en lectura; el orden definitivo de E5-A y los criterios de la primera conciliación controlada están en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24.7.

- **E5-A, bloque A ejecutado** (03/12/2026; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24.8):
  - `verificar_integridad()` sin problemas;
  - respaldo `uat/20261203T033549Z` y su ensayo de restauración, OK;
  - **P2-11 resuelto en el UAT:** versionado y regla de 30 días solo para las versiones no vigentes;
  - ningún dato operativo cambió.

- **E5-A, bloque B ejecutado** (03/12/2026; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24.9):
  - migración `20261204000100` en el UAT: 66 migraciones y 90 tablas;
  - ninguna de las 85 tablas existentes cambió (huella fila por fila);
  - integridad sin problemas;
  - respaldo `uat/20261203T130359Z` y su ensayo, OK;
  - revisión `rt-rma-uat-api-00054-xal` (`conc`, `4c4cf31`) sin tráfico; el 100 % sigue en `00052-gev`;
  - la herramienta de reinicio de `5a2f7f3` queda desactualizada y falla de manera segura.

- **E5-A, bloque C ejecutado; E5-A cerrada** (03/12/2026; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24.10):
  - **B1:** 55 de 55. Concilian Administración y Coordinación; Recepción y Técnico reciben 403. El acceso directo a las tablas se rechaza.
  - **Revisión anterior:** 16 de 16 lecturas autenticadas.
  - **PDF original por vista previa:** 10 páginas, 313 filas, 2106 unidades y 35 excepciones esperadas.
  - **Memoria en Cloud Run:** el lector llega a 205 MiB como máximo; el peor caso deja unos 165 MiB de margen sobre 512, sin OOM.
  - **Concurrencia:** el lector se serializa sin errores.
  - **Limpieza:** el sintético se borró por generación.
  - **Datos:** ningún cambio atribuible a E5-A; integridad sin problemas.
  - **Desviación autorizada:** el restablecimiento de la contraseña de `RECEP-001`.

- **E5-A aprobada y cerrada por el PO** (03/12/2026). Cloud Run sin cambios; P2-10 antes de la publicación definitiva; la ampliación de B1 (P2-34) y la recuperación de un respaldo real con la clave bajo custodia, antes de producción ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24.10).

- **E5-B.1 aprobada e integrada** (03/12/2026; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 25):
  - **Herramienta:** `CONC-0000` en remoto, solo para el UAT. Controles: destino, confirmación, SHA-256 y huella, y un respaldo verificado en el bucket (fuera y dentro de la transacción).
  - **Pruebas:** 36 casos nuevos con PostgreSQL local y Cloud Storage simulado.
  - **Revisión independiente:** el mayor y 4 menores, corregidos.
  - **Decisiones del PO:**
    - el corte va antes de las exclusiones;
    - en el UAT se acepta el riesgo residual de identificación; en producción, P2-35 es requisito previo;
    - el Job de respaldos no cambia (P2-36), y se mitiga con huellas antes y después del respaldo;
    - los saldos de los pendientes completan la carga histórica: no son un recuento actual.
  - **Ningún cambio** en el UAT ni en producción.

- **E5-B.2, verificación de solo lectura de los 15 SKU en el UAT** (03/12/2026): sin anomalías entre el PDF, el catálogo y los ingresos `INV-INICIAL`; sin duplicados confirmados. El resultado y la lista de los 19 servicios a excluir están en el listado privado (fuera del repositorio).

- **DEC-AJ-72 a 74, aprobadas para integrar por el PO** (07/12/2026; en el UAT desde el 08/12/2026; [`ajuste-inventario-pdf-discovery.md`](ajuste-inventario-pdf-discovery.md), sección 22; despliegue en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 25):
  - **Conciliación parcial automática (DEC-AJ-74):** se ajusta lo válido, todo o nada; lo dudoso queda en el historial con su motivo, sin movimientos. Los 15 SKU pendientes ya no bloquean nada.
  - **Protecciones:** un producto no se lleva a cero si podría ser un SKU desconocido, no se corrige dos veces lo que se ajustó a mano después del recuento y no se duplica el stock de un producto dado de alta después del corte.
  - **Corrección previa al corte** (08/12/2026): la protección del alta posterior miraba el neto de los movimientos, así que un producto cargado y consumido por completo después del recuento se volvía a sumar. Ahora queda en excepción. `CONC-0000` no estaba afectada.
  - **Ajuste individual por cantidad contada (DEC-AJ-73).**
  - **Una migración aditiva,** `20261207000100`, **aplicada en el UAT el 07/12/2026** con respaldo y ensayo antes y después. Decisiones en `rt-rma-app` `e4307da`; `business/` sincronizado.
  - **Vuelta atrás ensayada en local** con una conciliación parcial registrada ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 25.5).

- **Corte coordinado en el UAT** (08/12/2026, 21:34 UTC): backend `rt-rma-uat-api-00057-jiy` (`4b016a0`) y frontend `dpl_3Zi6LCy9pAm6YBNjHdHnkhw3qczP`. Los hallazgos de UX de la validación son P-40 ([`pendientes-producto.md`](pendientes-producto.md)), sin implementar.

- **Inicialización del inventario cerrada por el PO: `CONC-0000` registrada en el UAT** (08/12/2026, 23:23:54 UTC), con las 19 exclusiones, 239 ingresos vinculados y los 15 SKU pendientes; sin cambios de saldos ni movimientos ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 25.8).

**P-40 (08/12/2026):** interfaz de la conciliación simplificada, solo frontend ([`pendientes-producto.md`](pendientes-producto.md)). Aprobada por el PO con capturas. Integrada en `mvp-v2` (`d4c86ee`) y publicada en el UAT el 09/12/2026, 02:18 UTC: frontend `dpl_9gVosAxJgzUTQY6mYfUpmwiHSnLx`; backend y base sin cambios. Vuelta atrás: `vercel promote dpl_3Zi6LCy9pAm6YBNjHdHnkhw3qczP --scope ismaeldarruizbis-projects`.

**Siguiente:** aprobación funcional de P-40 por el PO, desde el navegador. La primera conciliación ordinaria necesita la autorización del PO.

### P-37 (02/12/2026): COMPLETADO EN UAT — VALIDACIÓN FUNCIONAL APROBADA

Configuración → Precios está publicada y validada con Administración:

- la matriz (`5a2f7f3`);
- el orden de la planilla (`95d9b60`);
- la navegación con desplazamiento (`a3ae3d7`): las seis comprobaciones dieron bien y no se guardó ningún precio.

Backend `rt-rma-uat-api-00052-gev`, frontend `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 23.2).

**Pendientes independientes:**

- P-38: una prueba controlada de guardado real antes de producción;
- los 38 registros de P-36 con decisión comercial;
- P-39: Multimarca.

#### Publicación

**Publicada el 02/12/2026 UTC:**

- Backend `rt-rma-uat-api-00052-gev`, al 100 % desde las 01:44:06.
- Frontend `dpl_PYzX4EAq8JHSvFLedReRQMSaYbfm`, promovido a las 01:46:21.
- Respaldo previo `uat/20261202T012933Z`, ensayado.
- Lectura autenticada de la revisión nueva: 9 de 9 endpoints en 200.
- Siguen los 292 precios, y las Órdenes e inventario sin cambios.

Falta la validación visual con Administración. Vuelta atrás: `00049-dux` y `dpl_BaDrGEkcQgA5CmYpjh44MQqV4yzk` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 21.1).

**Ajuste del orden publicado** (02:32:37 UTC). `95d9b60`, solo frontend: `dpl_F6UjDmKfcwUHCwTkQZk9V7kW1Ltf`, con la vuelta atrás a `dpl_PYzX4EAq8JHSvFLedReRQMSaYbfm`. La matriz replica el orden de filas y columnas de la planilla «Precios APPLE» (D-58.8, `rt-rma-app` `620176e`). Siguen los 292 precios, y las Órdenes e inventario sin cambios. **P-37: publicado en UAT, pendiente de validación visual final** con Administración ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 22.1).

**Corrección publicada en UAT, pendiente de validación visual** (02:49:59 UTC). `a3ae3d7`, solo frontend: `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU`, con la vuelta atrás a `dpl_F6UjDmKfcwUHCwTkQZk9V7kW1Ltf`. La celda activa queda siempre a la vista al navegar con las flechas. Siguen los 292 precios, el orden de la planilla y los trabajos de las Órdenes sin cambios. Cambió la cabecera de OR-000026 por uso real del UAT, ajeno al despliegue ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 23.1).

#### Implementación

Configuración → Precios (DEC-AJ-58), en `feat/p37-matriz-precios` (`5a2f7f3`):

- Modelos Apple por Tipos + Variante, con celdas editables.
- Copiar y pegar rangos y filtros.
- Estados de las celdas, con las incompatibles deshabilitadas.
- Revisión anterior → nuevo, guardado agrupado y auditado (reutiliza la importación) e historial.

Las ediciones concurrentes quedan resueltas con un bloqueo de las escrituras de precios y la huella de la vista previa: 409 si otro usuario cambió un precio. Sin migraciones ni tablas nuevas. Pruebas focalizadas en verde; no se probó en el navegador. Falta la autorización para publicar backend y frontend ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 21). Detalle: [`analisis-pestana-precios.md`](analisis-pestana-precios.md), sección 8.

### Precios Apple (01/12/2026): 292 precios cargados en el UAT

**Carga aplicada (02/12/2026, 00:52 UTC; GO):** importación `7318108c…`.

- 292 precios activos, que son exactamente los aprobados. Todos tienen compatibilidad activa y auditoría completa.
- Ninguno de los 38 pendientes.
- Las Órdenes, idénticas por huella. Modelos, Tipos, compatibilidades e inventario, sin cambios.
- La vista previa repetida da 0 cambios.

Falta revisar «+ Trabajo» en el navegador. Detalle: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 20.

#### Normalización de la matriz real

Se procesó la matriz real del negocio (pestaña «Precios APPLE» de su hoja de Google, exportada como CSV sin editar y guardada fuera del repositorio). La herramienta suma una lectura explícita de importes con coma de miles (`--formato-importes miles-coma`), el estado NO TIENEN y el archivo `celdas_ignoradas.csv`. No cambian backend, frontend ni base. Pruebas de la herramienta: 47/47, y `ruff` sin observaciones.

Con las correspondencias confirmadas por el negocio:

- 292 precios listos para cargar, de 25 modelos y 15 Tipos, todos con compatibilidad activa;
- la vista previa local del importador da 292 nuevos y 0 errores;
- 38 registros requieren decisión: D2 a D4 y la fila agrupada «12 - 13 MINI».

No se cargó nada en el UAT. Detalle: [`pendientes-producto.md`](pendientes-producto.md), P-36.

**Carga preparada:** sigue habiendo 292 precios, todos nuevos y verificados contra la base del UAT. El respaldo `uat/20261202T000627Z` está ensayado (`ENSAYO_RESTAURACION_OK`) y la vuelta atrás, lista. Las Órdenes no cambian: la importación solo escribe en las tablas de precios y auditoría, y hay huellas para comprobarlo. Falta la vista previa en la aplicación y la autorización para aplicar ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 20).

Se registró P-37, la pestaña «Precios» con una matriz editable. El análisis funcional y técnico, con las decisiones de diseño registradas y sin implementar, está en [`analisis-pestana-precios.md`](analisis-pestana-precios.md).

#### Antes: diagnóstico y normalización preparada

Diagnóstico de los precios por modelo y de la importación existente (DEC-AJ-12 y 13). El importador ya cubre la vista previa, la aplicación todo o nada, la auditoría y la idempotencia. Rechaza CONSULTAR y NO HAY, acepta un 0 con solo un aviso y no valida la compatibilidad. El UAT no tiene precios. Detalle, inconsistencias y decisiones pendientes D1 a D6: [`pendientes-producto.md`](pendientes-producto.md), P-36.

Preparada la herramienta [`herramientas/precios_apple`](../herramientas/precios_apple/README.md), que normaliza la matriz para el importador existente. No cambia backend, frontend ni base. Falta la matriz del negocio (pendiente de acceso). No se cargó ningún precio.

### «Repuestos necesarios» publicado en UAT (01/12/2026): solo frontend

Frontend `dpl_DLHogieLw2bmTrTtxGwQSLaqBCo4` (`4573d0a`, rama `fix/uat-repuestos-necesarios`) promovido a las 16:38 UTC: el selector de los materiales previstos de un Tipo de Reparación ofrece solo Repuestos y los textos dicen «Repuestos necesarios». Backend `00049-dux` sin cambios. Vuelta atrás: `vercel promote dpl_fLq2gSM4q2majN3oise13GMsnWSM`. Detalle: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 17. Pendientes para otra iteración: P-34 y P-35 de [`pendientes-producto.md`](pendientes-producto.md).

**Publicado a las 17:20 UTC (`dpl_B2SJhwBPXWk4vemgpHqYzbcHxbvK`, `d087f2c`; vuelta atrás `dpl_DLHogieLw2bmTrTtxGwQSLaqBCo4`):** «Repuestos necesarios» solo por categoría de Repuestos (decisión del negocio del 01/12/2026). Se retiran los repuestos específicos de la configuración, los que ya existían se conservan y P-34 queda cerrado. Solo frontend; en el UAT no había repuestos específicos configurados. Detalle: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 18. Regla registrada en `rt-rma-app` (DEC-AJ-14 actualizada, `594b81a`, en `origin/spec/catalogo-productos-v2`) y `business/` sincronizado.

**P-35, publicado a las 19:24 UTC (`dpl_BaDrGEkcQgA5CmYpjh44MQqV4yzk`, `536ff4e`; vuelta atrás `dpl_B2SJhwBPXWk4vemgpHqYzbcHxbvK`):** nombre completo del Tipo de Reparación («Tipo — Variante — precio») en los selectores de trabajos de la Orden. Solo frontend; sin cambios de datos. Detalle: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 19.

### `uat2-rc1` publicado en UAT (01/12/2026): VAL-39, VAL-40 y catálogo de productos

**Publicado a las 13:01 UTC:** backend `rt-rma-uat-api-00049-dux` (`7c24963`) y frontend `dpl_fLq2gSM4q2majN3oise13GMsnWSM`; 65 migraciones; las 8 Órdenes preservadas; sin errores desde el corte. Vuelta atrás: `00047-hey` + `dpl_9GRWCCRVu76NJgrV7Nz2rB8jbRtr`. Detalle: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 14.5. Siguen sin ejecutar VAL-41, la carga del catálogo y los saldos; lo próximo: los Tipos de la Mesa activa.

Preparación:

**Estado real del UAT, verificado de solo lectura** ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 14.0): UAT 1 y VAL-38 se publicaron el 30/11/2026 (backend `00047-hey`, `3e598b0`; 63 migraciones; inicialización de UAT 1 aplicada a las 01:57 UTC) sin quedar registrados en este repositorio. Hoy hay 8 Órdenes (`OR-000007` a `OR-000019`) y se preservan: **sin inicialización ni eliminación**.

- **Candidata:** `feat/catalogo-productos-v2`, etiqueta local `uat2-rc1`; CI en verde (cinco workflows, `7c24963`). Faltan **2 migraciones** aditivas (65 en total).
- **Ensayos:** sobre el estado real, 27 de 27 (convivencia con `00047-hey`, versión nueva y vuelta atrás con una Orden de Recepción); despliegue completo con la carga, los saldos y la edición, 91 de 91.
- **Autenticación y Secret Manager:** listos en la plantilla publicada (secreto de Auth con versión fijada y acceso solo del backend; `RMA_ENTORNO=uat`).
- **Mesas:** la única Mesa activa no tiene ningún Tipo habilitado (faltan 22): ningún técnico puede tomar Órdenes. Se corrige desde Configuración, sin código (sección 14.4).
- **No ejecutado:** el despliegue, VAL-41, la carga del catálogo y los saldos. La carga en el UAT necesita habilitar un entorno remoto en `scripts.catalogo_productos`.

### Cierre del catálogo y preparación de la carga inicial (01/12/2026): en local, sin cargar datos reales

Misma rama `feat/catalogo-productos-v2`, commits locales, sin push. Detalle en [`catalogo-productos.md`](catalogo-productos.md) §6 y §8.

- **Ruta anterior (`ecdd55d`):** `/api/admin/supplies` exige Clase y Categoría válidas y no duplica; mantiene los heredados sin categoría.
- **Tabla maestra y saldos (`c5b1245`):**
  - «Batería» y «Batería autoprogramable» son categorías de Repuestos distintas (`categorias_base.json`);
  - el SKU original es el código del producto;
  - los servicios se excluyen;
  - lo no validado y los posibles duplicados van a revisión;
  - los saldos iniciales se registran como INGRESO auditados e idempotentes, nunca desde las compras.
- **Conciliación y Excel (`4ed4046`):** cruce con las compras por SKU exacto y Excel de revisión para el negocio.
- **Especificación:** DEC-AJ-57 en `rt-rma-app` `adf6fe0`; `business/` sincronizado.
- **Pendiente:** el CSV y el PDF del negocio no se recibieron. No se armó la tabla maestra real ni se cargó nada. Orden seguro (§8): inventario del heredado, respaldo, VAL-41, catálogo, saldos y conciliación final.

### Catálogo de productos v2 y VAL-41 (30/11/2026): en local, sin desplegar

Rama `feat/catalogo-productos-v2` (worktree propio) sobre `feat/val39-val40` (`199b9ba`), commits locales, sin push. **No se despliega ni se carga el catálogo hasta validar la estructura y la carga.** Detalle en [`catalogo-productos.md`](catalogo-productos.md).

- **Modelo (`2ba84f9`):** Producto → Clase (Repuesto, Insumo, Herramienta) → Categoría de esa Clase, sobre `rma.insumo` (mismos IDs e historial). Migración aditiva `20261203000100`: lo existente queda Repuesto y heredado. Además:
  - compatibilidades de Repuestos aprobadas y pendientes, con la marca del equipo;
  - solo los Repuestos se reservan y descuentan por Detalle;
  - cambio de Clase con historial, auditado: la reserva activa bloquea y la pieza sin empezar se anula con `RECLASIFICACION`.
- **Pantalla (`8d79a81`):** Configuración → Productos, con tabla, filtros, selección de fila, «Editar producto» y Categorías con Clase.
- **Importación (`139b93c`):** formato normalizado, vista previa con huella, importar todo o nada; solo bases locales. **El archivo «Pedidos para sistema» no se recibió:** no se cargó nada.
- **VAL-41 (`ed48f21`):** inventario de solo lectura y depuración controlada (eliminable, conservar inactivo, requiere tratamiento), ensayada en base descartable. Sin ejecución real.
- **Especificación:** `rt-rma-app` `spec/catalogo-productos-v2` `06f8e9d` (DEC-AJ-51 a 56); `business/` sincronizado.
- **Pruebas:** JSON 2475 pasan y 29 omitidas, más la matriz de permisos corregida (10 de 10); PostgreSQL 735 de 735; frontend 437 de 437, typecheck y build; navegador (tabla y edición) 14 de 14.

### VAL-39 y VAL-40 (30/11/2026): en local, sin desplegar

Rama `feat/val39-val40` sobre `3e598b0` (VAL-38), commits locales, sin push. **No se despliega hasta que el negocio apruebe visualmente los comprobantes.**

- **VAL-39 (DEC-AJ-49, `0e93219`):** la observación de la Orden creada desde un Equipo RT es opcional. Sin observación (o solo espacios) la Orden se crea con la falla vacía y sin observaciones; los documentos dicen «sin observaciones». Permisos, vínculo con el producto, Orden activa única e identificación del equipo, sin cambios.
- **P-29 (`f9bfcc6`):** «Corregir los datos del ingreso» de una Orden de Equipo RT también se guarda sin observación. Cliente Externo y Garantía RMA, igual que antes (misma validación y misma respuesta).
- **VAL-40 (DEC-AJ-50, `5b06c3f`):** cabecera institucional única para los comprobantes nuevos, en el PDF del servidor (ingreso y autorización) y en la vista imprimible (recepción, entrega y garantía):
  - logo (o el nombre de la empresa mientras no haya logo oficial), contacto e identificación fiscal **solo si están cargados**, tipo de comprobante, Orden, número, versión y emisión, y el panel de Cliente (o Equipos RT) y Equipo;
  - colores e imagen en un solo lugar: [`app/core/marca.py`](../app/backend/app/core/marca.py) y [`marca.ts`](../app/frontend/src/features/ordenes-reparacion/marca.ts); el logo se reemplaza dejando el archivo;
  - cada documento nuevo guarda en su copia `contenido.plantilla = 'institucional-1'` (**sin migración**; la columna `plantilla_version` sigue vacía, como piden las pruebas A4). Los emitidos antes se ven e imprimen igual que antes: PDF idénticos byte a byte, con prueba;
  - la plantilla no cuenta al comparar contenidos (`mismo_contenido`), así que no hay duplicados ni versiones nuevas por esto;
  - acento violeta institucional (`1702171`), provisional `#6D28D9`, en lugar del naranja; un solo valor en `core/marca.py` y `marca.ts`.
  Las Órdenes de Equipo RT siguen sin generar comprobantes (HP-REP-002).
- **Especificación:** `rt-rma-app` `spec/ajustes-funcionales` `8dc367e` (DEC-AJ-49 ampliada con P-29 y DEC-AJ-50 con el violeta); `business/` sincronizado.
- **Pruebas (con P-29 y el violeta):** JSON 2460 pasan y 29 omitidas, sin fallas; PostgreSQL 716 de 716; frontend 431 de 431, typecheck y build; navegador sobre una pila descartable: VAL-39 6 de 6, P-29 9 de 9 y vistas imprimibles 5 de 5.
- **Pendiente del negocio** ([`pendientes-producto.md`](pendientes-producto.md), P-27 y P-28): logo oficial, valor oficial del violeta, el remito de referencia (no recibido; la comparación queda pendiente) y los datos de la empresa en el UAT; aprobar las muestras de `C:\Users\isma_\repositorios-rt\muestras-comprobantes-val40\`.
- **Despliegue:** [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.6 (preparado, sin ejecutar).

### Preparación final de UAT 1 (29/11/2026): candidata `uat1-rc7`, lista para la autorización final

- **Decisión:** temporal aleatoria en todos los entornos, UAT incluido; sin `123456` ni cambios en Supabase Auth (DEC-AJ-48, `rt-rma-app` `1d7fd3f`; sin cambios de código).
- **`rma_validacion`:** respaldo `rma_validacion_respaldo_val37` (verificado) y solo la migración `20261202000100`, sin cambios de datos. Usuarios probados 19 de 19; el usuario de prueba `USR-001` queda inactivo. Órdenes y catálogos, sin cambios.
- **Inventario del UAT: no obtenido.** Sin acceso seguro desde esta sesión; queda `inventario-uat1` (solo lectura) para la persona responsable.
- **Commits:**
  - `0dfccb5` y `aa65d62`: inventario de solo lectura (con los candidatos de B y D) y humo posterior sin TR fijos;
  - `937053e`: la clave ficticia que bloqueaba el control de secretos del CI;
  - `6fea1a4`: `git diff --check`;
  - la sincronización de `business/` y la documentación.
- **Pruebas:**
  - JSON 2427 pasan y 29 omitidas, sin fallas;
  - PostgreSQL 710 de 710;
  - frontend 419 de 419, typecheck, build, lint y validaciones;
  - reutilizados: el ensayo del despliegue 74 de 74, el navegador 25 de 25 y el humo 13 de 13.
- **Procedimiento:** [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.5; detalle en [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «Preparación final».
- **Falta (con autorización):**
  - el inventario y la confirmación de las Órdenes descartables;
  - el secreto de Supabase en Secret Manager;
  - la verificación de Auth;
  - los pasos 2 a 15 de la sección 13.5.

### Preparación del despliegue de producción (29/11/2026): ensayada en local, sin ejecutar

- **Documento:** [`DESPLIEGUE_PRODUCCION.md`](DESPLIEGUE_PRODUCCION.md): arquitectura, variables, procedimiento, recuperación, costos y bloqueantes.
- **Terminado:** herramienta de inicialización (referencia, primer Administrador y verificación), `TR-OTROS` en las cargas de referencia (en una base nueva, agregar «Otros» respondía 500) y ensayo desde cero, 40 de 40. Sin cambios en `app/backend/app/` ni `app/frontend/`: no hay candidata nueva.
- **Falta:** aprobar UAT 1; autorizar recursos y costos; las entradas de producción en `entornos.json`; precios, usuarios y Mesas reales; integrar. Nada se creó ni se desplegó.
- **Próximo paso de producción:** decidir el proyecto GCP, el plan de Supabase y Vercel y quiénes serán los dos Administradores.

### RC6 (29/11/2026): usuarios, roles y contraseñas (VAL-37); candidata `uat1-rc6`

- **Decisión:** DEC-AJ-48 en `rt-rma-app` `3abef0f`; `business/` sincronizado (`745f949`).
- **Detalle:**
  - [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «RC6»;
  - política, endpoints, sesiones, configuración y riesgos en [`autenticacion.md`](autenticacion.md), sección 7;
  - procedimiento en el UAT en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.4.
- **Terminado (commits locales):**
  - `9affa65`: backend y migración 21. Alta, edición, estado, restablecimiento y acceso por la API de administración de Supabase Auth. Cambio propio con política, cambio obligatorio en el backend, sesiones cerradas por `sesiones_desde`, bloqueo por intentos y auditoría sin secretos;
  - `c92b26b`: Configuración → Usuarios, la pantalla de cambio obligatorio y «Cambiar contraseña»;
  - `8d4797a`: ensayo del despliegue, 74 de 74.
- **Pruebas:**
  - backend JSON 2459 de 2460 (la falla, corregida después);
  - PostgreSQL completa 708 de 709 (la falla es de tiempos bajo carga; sola, 3 de 3);
  - frontend 419 de 419, typecheck y build;
  - `validate:all` y `validate:v1.4`;
  - navegador 25 de 25.
- **Pendiente en el UAT (con autorización):**
  - la clave secreta de Supabase en Secret Manager;
  - `RMA_ENTORNO=uat` y `RMA_CONTRASENA_TEMPORAL_FIJA=true`;
  - decidir el largo mínimo de Supabase Auth (hoy 10, que rechaza `123456`);
  - las cuentas de prueba, el primer ingreso y el restablecimiento.
- **Riesgos:** la clave secreta tiene alcance de proyecto; una persona puede cambiar su contraseña llamando a Supabase directamente, con el mínimo de Supabase (P2-27).
- **Próximo paso:** decidir el largo mínimo de Supabase Auth en UAT y autorizar el inventario de solo lectura del UAT.

### RC5 (29/11/2026): inicialización limpia de UAT 1, Categoría obligatoria y Multimarca general; candidata `uat1-rc5`

- **Decisiones:** DEC-AJ-44 a 47 en `rt-rma-app` `3782e24`. Cierran ABI-54 (opción C), ABI-55 y ABI-56; `business/` sincronizado (`3cb7e89`). VAL-36, cerrado por la confirmación manual del usuario.
- **Detalle:** [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «RC5»; modelo y restricciones en [`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 15; procedimiento y recuperación en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.3.
- **Terminado (commits locales):**
  - `d00fb75`: todo Tipo con su Categoría. Migración 19; 409 `TIPO_SIN_CATEGORIA`; transición para los heredados con historial;
  - `dfc3279`: compatibilidad general de Diagnóstico y Limpieza y mantenimiento · Multimarca con cualquier modelo no Apple. Migración 20; la misma regla en backend y frontend;
  - `9a9405a`: `inicializar-uat`, en una transacción verificada, auditada e idempotente: cero Órdenes, cero Tipos heredados y el catálogo aprobado;
  - `537d4ed`: el ensayo del despliegue, 73 de 73;
  - `baea892`: los comentarios de la vista nueva y tres expectativas de pruebas.
- **`rma_validacion`** (sin reinicio de Órdenes; respaldo `rma_validacion_respaldo_rc5`):
  - migraciones 18 a 20;
  - TR-005 a TR-008 depurados;
  - CR-016 y CR-017 cargados;
  - 17 / 22 / 433; TR-001 queda;
  - las 15 Órdenes, sin cambios.
- **Pruebas:**
  - backend JSON: 2425 de 2426; la que falló esperaba la lista de entornos anterior, corregida en `baea892` y repetida;
  - PostgreSQL completa: 753 de 755 en la corrida completa; las 2 fallas eran expectativas (la vista nueva en el conteo y sus comentarios, y un Tipo de prueba de las pruebas SQL), corregidas en `baea892` y repetidas (19 de 19);
  - frontend 411 de 411, typecheck y build;
  - `validate:all` y `validate:v1.4`;
  - ensayo del despliegue 73 de 73.
- **Pendiente en el UAT (con autorización):**
  - las 20 migraciones (62 en total);
  - el inventario y la confirmación de las Órdenes descartables;
  - el respaldo posterior a las migraciones;
  - `inicializar-uat`;
  - el despliegue de la candidata;
  - la sincronización de Ventas y Productos RT;
  - el borrado por nombre de las fotos y los PDF sin Orden.
- **Riesgos:**
  - los E2E V1.4, UX e integral usan TR-001 y TR-002: se corren antes de inicializar y adaptarlos es posterior;
  - después de inicializar, solo el respaldo previo devuelve las Órdenes eliminadas.
- **Próximo paso:** autorizar el inventario de solo lectura del UAT y confirmar qué Órdenes son descartables.

### VAL-36 (29/11/2026): «Registrar Check-in» abre su formulario; sin candidata nueva

- **Causa:** regresión de VAL-30. Antes de que la reparación esté lista el check-in llega en `acciones_custodia` y ningún componente montaba su formulario: el botón de «Cliente y equipo» abría una clave sin ventana.
- **Corrección:** `f7bf490`, solo frontend; el detalle está en [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «VAL-36».
- **Pruebas:**
  - en el navegador, reproducido con el código anterior y 9 de 9 con la corrección;
  - frontend 394 de 394, typecheck y build;
  - backend focalizado: 91 de 91 en JSON y 8 de 8 en PostgreSQL.
- **Integración con VAL-35:** está sobre los commits de VAL-35, en la misma rama; no se etiquetó una candidata, porque siguen abiertos los bloqueantes de VAL-35 (ABI-54 y ABI-56).
- **Próximo paso:** repetir la validación manual del check-in en `rma_validacion` y decidir ABI-54.

### VAL-35 (28/11/2026): depuración y reorganización del catálogo de reparaciones; sin candidata nueva

- **Estado:** [`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 14, y [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «VAL-35». Sin push, merge ni despliegue; nada en el UAT ni en `rma_validacion`. `uat1-rc4` sigue siendo la candidata.
- **Terminado:**
  - **Catálogo (DEC-AJ-42):** CR-016 Diagnóstico y CR-017 Limpieza y mantenimiento, con Apple y Multimarca; 54 compatibilidades Apple nuevas (433 incluidas; las 379 anteriores, iguales); Multimarca sin modelos; sin precios ni insumos inventados. El inventario no elige la variante de un Tipo existente sin evidencia de marca. Commit `e1e3bae`.
  - **Depuración de Tipos heredados (DEC-AJ-42):**
    - migración aditiva `20261130000100` (la 18 pendiente en el UAT) con el diagnóstico y la depuración en la base;
    - subcomando `depurar-tipos`, con vista previa, huella, autorización, respaldo, todo o nada, sin cascada, auditoría, idempotencia y verificación posterior.

    Commit `0c73d3e`.
  - **Configuración (DEC-AJ-43):** sin «Tipos sin clasificar» ni alta de tipos sueltos; «Pendientes de migrar» y una consulta; eliminar un Tipo lo quita de las Mesas (el error de TR-002). Commit `1cff651`.
  - `business/` sincronizado con `rt-rma-app` `ae1bd8a` (DEC-AJ-42 y 43; ABI-54 a 56).
- **Ensayado solo en copias descartables** (`rma_val35_copia`; respaldo `rma_validacion_respaldo_val35`):
  - la carga incremental suma 2 Tipos, 4 combinaciones y 54 compatibilidades;
  - la depuración con TR-001 se rechaza entera;
  - con TR-002, TR-005 y TR-006 elimina TR-005 y TR-006 con 2 Mesas, 55 precios y 2 requisitos;
  - Órdenes y trabajos iguales, sin huérfanos; repetida, sin cambios.
- **Bloqueantes funcionales (no se etiquetó una candidata):**
  - TR-007 y TR-008 frente a CR-016 y CR-017 (ABI-54);
  - la autorización para depurar `rma_validacion` y el inventario del UAT (ABI-56).
- **Posterior:** Multimarca con un modelo técnico no Apple (ABI-55).
- **Próximo paso:** decidir ABI-54 (A, B, C o D) y autorizar, o no, la depuración de TR-005 y TR-006 en `rma_validacion`.

### VAL-34 y VAL-22 (28/11/2026): candidata `uat1-rc4`

- **VAL-34**, regresión de VAL-30 en `uat1-rc3`: «Crear la orden» quedaba deshabilitado porque el estado del formulario seguía exigiendo la verificación del alta. La causa fue un parche que salteó una eliminación. Corregido en `39fd0ac` sin cambiar ninguna regla: el check-in queda pendiente y se registra desde la Orden.
- **VAL-22:** sin el párrafo explicativo del alta en Cliente Externo.
- **Pruebas:** backend 123 de 123, PostgreSQL 76 de 76, frontend 385 de 385, typecheck y build. Detalle en [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «VAL-34 y VAL-22».
- **Próximo paso:** repetir la prueba A en el navegador con `uat1-rc4`.

### Correcciones VAL-30 a VAL-32 (28/11/2026): candidata `uat1-rc3`; UAT 1 sin habilitar

- **Estado:** [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «Correcciones VAL-30 a VAL-32». Sin push, merge ni despliegue; nada en el UAT.
- **Terminado:**
  - **VAL-32 (DEC-AJ-41):** «+ Trabajo» y cada trabajo muestran Tipo, Variante, Modelo técnico y precio (o «Pendiente de definición»), sin cambios en la compatibilidad. Commit `fd67e40`.
  - **VAL-31 (DEC-AJ-40):** el precio histórico ya se cumplía. Se agregaron pruebas de regresión con el precio por modelo editado e importado. Commit `059eeef`.
  - **VAL-30 (DEC-AJ-39):** «Registrar Check-in» junto al Equipo, desde el alta hasta la entrega, con observación. «Nueva Orden» ya no pregunta por la verificación. Las reglas de garantía no cambian. Migración aditiva `20261129000100`, la 17 pendiente en el UAT. Commits `c87a0ba` y `f320eea`.
  - `business/` sincronizado con `rt-rma-app` `dc3ff68`.
- **Pruebas:**
  - backend en JSON: 2369 pasan, 29 se saltean;
  - PostgreSQL focalizado: 115 de 115;
  - frontend 383 de 383;
  - typecheck, build, `ruff` y `validate:all` en verde;
  - ensayo del despliegue con las 17 migraciones 49 de 49 (UX 47, V1.4 60, integral 63) y de la recuperación 32 de 32.
- **Falta:**
  - BLOQUEANTE: la pasada en el navegador;
  - PENDIENTE (negocio): si un check-in temprano debe reconfirmarse al entregar;
  - lo de la sección siguiente (inventario, carga en el UAT, aceptación de la vuelta atrás, push e integración).
- **Próximo paso:** la prueba A en el navegador sobre `rma_validacion` (levantar el frontend en `5173`).

### Cierre técnico para UAT 1 (28/11/2026): candidata `uat1-rc2`; UAT 1 sin habilitar

- **Estado:** [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «Cierre técnico» y sección 9. Sin push, merge ni despliegue; UAT, producción y Gestión RT sin tocar. Nada se ejecutó contra el UAT.
- **Terminado:**
  - herramienta de carga aislada, `inventario` y `cargar-base` ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 13):
    - sin HTTP y solo hacia los entornos permitidos (`entornos.json`), con el destino identificado por la URL y por el servidor;
    - vista previa `READ ONLY` con huella verificable (también dentro de la transacción), autorización y respaldo obligatorios;
    - `SERIALIZABLE`, idempotente, auditada y con verificación posterior;
    - vínculos solo si están aprobados y son del mismo entorno;
  - inventario de solo lectura con correspondencias y conflictos de reutilización, probado con 42 y 58 migraciones;
  - hallazgo corregido: la vista previa de los vínculos bloqueaba la fila del Tipo (`FOR UPDATE`);
  - recuperación ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 13.1 y 13.2):
    - `00042-suw` tiene dos incompatibilidades con VAL-15 (la autorización y el comprobante emitido) y ninguna otra;
    - el punto de recuperación es el respaldo posterior al despliegue;
    - `04_posteriores_al_respaldo.sql` informa lo que se perdería;
    - ensayo de recuperación 32 de 32.
- **Falta:**
  - BLOQUEANTE: la validación en el navegador;
  - PENDIENTE (autorización): el inventario del UAT y sus vínculos, la carga en el UAT, push, integración y despliegue;
  - PENDIENTE (aceptación): perder lo posterior si después de la pasada manual hubiera que volver a `00042-suw`.
- **Próximo paso:** la pasada en el navegador sobre `rma_validacion`. Después, con autorización: inventario del UAT, push e integración de `uat1-rc2` y despliegue (sección 13 de `DESPLIEGUE_UAT.md`).

### Cierre de bloqueantes de UAT 1 (27/11/2026): código listo para pedir el despliegue; UAT 1 sin habilitar

- **Estado y entregable:** [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), secciones 0 y 9. Sin push, merge ni despliegue; UAT, producción y Gestión RT sin tocar.
- **Terminado:**
  - DEC-AJ-38 aprobada y registrada (`rt-rma-app` `eb0bfbc`). La fecha de DEC-AJ-35 a 38 se corrigió en `09d59f2`, y `business/` está sincronizado con `09d59f2`;
  - carga aplicada en `rma_validacion`, con respaldo `rma_validacion_respaldo_20261128`: 15 Tipos, 18 combinaciones (TR-003 y TR-004 reutilizados) y 379 compatibilidades; histórico idéntico al respaldo ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 10);
  - E2E de UX adaptado al alta sin trabajos, y las herramientas de reinicio y limpieza del E2E con las 13 tablas nuevas (regresión real: habrían abortado en el UAT);
  - ensayo local del despliegue: 16 migraciones sobre las 42 del UAT, carga, E2E UX 47, V1.4 60 e integral 63 con limpieza selectiva, y vuelta atrás. 49 de 49 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13);
  - escenarios A a E verificados por API (23 de 23) en una copia descartable. **La pasada en el navegador no se hizo:** no hubo navegador disponible;
  - procedimiento de carga controlada en el UAT diseñado, con inventario, preflight y verificación SQL de solo lectura probados en local ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 13);
  - versión candidata `uat1-rc1` (etiquetas locales en los dos repositorios).
- **Commits** (locales):
  - `rt-rma-app`: `09d59f2` (fecha de DEC-AJ-35 a 38);
  - `rt-rma-mvp`:
    - `666d6d8`: reinicio y limpieza del E2E con las 13 tablas nuevas;
    - `176acd8`: E2E de UX y datos de validación con el alta sin trabajos;
    - `91cec83`: ensayo del despliegue, verificación por API y SQL de la carga en el UAT;
    - `ceaef47`: `business/` de `09d59f2`;
    - `58ec586`: inventario de 85 tablas;
    - más el commit de esta documentación.
- **Pruebas:**
  - backend en JSON: 2351 pasan y 29 se saltean;
  - `tests/postgres` completo: 652 pasan y 1 falla de inventario, corregida (18 de 18 después);
  - frontend 373 de 373;
  - typecheck, build, `ruff` (como el CI) y `validate:all` en verde.
- **Restricción nueva de vuelta atrás:** `00042-suw` no lista Órdenes si existe una con un trabajo de Recepción autorizado sin canal (VAL-15). La consulta previa está documentada.
- **Falta:**
  - BLOQUEANTE: aprobar e implementar la ejecución aislada de la carga en el UAT;
  - BLOQUEANTE: la pasada en el navegador;
  - PENDIENTE: decidir la vuelta atrás después de la pasada manual;
  - PENDIENTE, con autorización: el inventario del UAT, push, integración y despliegue.
- **Próximo paso:** aprobar la ejecución aislada (sección 13.2) y hacer la pasada en el navegador sobre `rma_validacion`. Después, autorizar el push y la integración de `uat1-rc1`.

### Preparación de UAT 1 (27/11/2026): no listo para desplegar (reemplazada por el cierre de bloqueantes)

- **Estado:** [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md).
- **Listo:**
  - el esquema local;
  - el catálogo validado (15 Tipos, 18 combinaciones y 379 compatibilidades, con las 26 de Botón home excluidas);
  - la reutilización de TR-003 y TR-004 implementada y probada en vista previa;
  - las equivalencias probadas en una base descartable;
  - los escenarios A a E preparados;
  - pruebas focalizadas 378 y 137 de 137, frontend 373 de 373.
- **Bloqueantes:**
  - aprobar los planes de tipos anteriores y de exclusiones;
  - aplicar la carga y ensayar los escenarios en local;
  - un modo autorizado y autenticado para cargar el catálogo en el UAT;
  - adaptar el E2E de UX de Recepción al alta sin trabajos.

### Integración de modelos RT con el catálogo maestro, C1 a C4, en local (27/11/2026)

- **Rama:** `feat/ajustes-funcionales-uat`, commits locales; sin push ni despliegue.
- **Implementado (DEC-AJ-35 a 37):** `34fdcaa` (backend, migración y pruebas) y `1f798d4` (frontend):
  - una sola regla de equivalencia de modelos (conciliación, alta en Configuración, carga del catálogo y Ventas);
  - tabla versionada `equivalencia_modelo` (`tp_id` → `MOD-…`, una vigente por producto);
  - propuesta automática en cada sincronización (vinculado, ambiguo o pendiente, sin crear modelos);
  - administración en Configuración › Modelos de equipo;
  - la Orden de Equipos RT toma el `MOD-…` de la equivalencia aprobada.
  - Detalle en [`catalogo-modelos-maestro.md`](catalogo-modelos-maestro.md), sección 10.
- **Migración:** `20261128000100_equivalencia_modelo.sql`, aditiva, aplicada solo a `rma_validacion` (sin cambios en sus datos). Quedan 16 pendientes para el UAT.
- **`business/`:** sincronizado con `rt-rma-app` `b44488b`.
- **Pruebas:** backend completo en JSON 2348 pasan y 29 se saltean (la única falla, una prueba de arquitectura por un nombre de variable, se corrigió en el código y su suite pasa); PostgreSQL de las 14 suites afectadas 144 de 144 y, tras la corrección, equivalencias 10 de 10; frontend 373 de 373; typecheck, build, `ruff`, `validate:all` y `validate:v1.4` en verde. Sin `tests/postgres` completo, E2E ni pasada en navegador.
- **Falta:** sincronizar las copias en `rma_validacion` y revisar las equivalencias, C5 y C6, el QA integral y, con autorización, push, integración y despliegue.

### Catálogo maestro de modelos: diagnóstico (27/11/2026)

- **Rama:** `feat/ajustes-funcionales-uat`, commits locales; sin cambios estructurales ni cargas; las bases solo se leyeron.
- **Diagnóstico:**
  - el maestro es `rma.modelo_equipo` (`MOD-…`);
  - los 27 modelos Apple ya existen, ninguno falta y ninguno requiere revisión (3 por equivalencia normalizada: XR, XS y XS Max);
  - 9 modelos del maestro no tienen compatibilidades;
  - las Órdenes de Equipos RT no guardan el modelo técnico.
- **Conciliación:** `scripts/conciliar_modelos.py` y `catalogo_reparaciones/conciliacion_modelos.csv`, reproducible y con 7 pruebas.
- **Propuesta:** C1 a C6, pendientes de aprobación ([`catalogo-modelos-maestro.md`](catalogo-modelos-maestro.md)).

### Catálogo de reparaciones, iteración 2, en local (27/11/2026)

- **Rama:** `feat/ajustes-funcionales-uat`, commits locales; sin push ni despliegue; `rma_validacion` sin cambios.
- **Hecho:** `60fac6e` (herramienta) y `0c7c2c8` (datos):
  - matriz aprobada de 15 Tipos y 18 combinaciones Tipo + Variante, con la denominación de origen;
  - 405 compatibilidades Apple (15 combinaciones × 27 modelos), sin diferencias;
  - `proponer` acepta el listado completo de módulos Multimarca en TXT, CSV o XLSX sin cambios en el script; repetidos, posibles duplicados y `pendientes_revision.csv`;
  - el listado completo **no está disponible**: se procesaron solo los cinco ejemplos de los pedidos, todos pendientes de revisión; 0 compatibilidades Multimarca;
  - inventario de los 9 tipos anteriores de `rma_validacion`, tabla de correspondencias y plan de transición, pendiente de aprobación.
  - Detalle en [`catalogo-reparaciones.md`](catalogo-reparaciones.md), secciones 6, 7, 10 y 12.
- **`business/`:** sincronizado con `rt-rma-app` `74af25b` en `93f2d1a`.
- **Pruebas:** focalizadas del backend 223 de 223, PostgreSQL del catálogo 11 de 11 y frontend 369 de 369; `cargar` en vista previa contra `rma_validacion` sin cambios en la base; `validate:all` y `validate:v1.4` en verde.
- **Falta:** el listado completo de módulos Multimarca, la aprobación de la carga y del plan de los tipos anteriores, y la revisión de las compatibilidades Apple que no correspondan (P-26).

### Catálogo de reparaciones Tipo → Variante → Modelo en local (27/11/2026)

- **Rama:** `feat/ajustes-funcionales-uat`, commits locales; sin push ni despliegue.
- **Implementado (DEC-AJ-31 a 34):** `51dfea8` (backend, migración, archivos y script de carga) y `f1d71d0` (frontend):
  - jerarquía Tipo de Reparación (`CR-…`) → Variante (Apple, Apple-express, Multimarca) → Modelo; cada Tipo + Variante es un `TR-…` existente, así que precios, importación, insumos, Mesas, puntajes, garantías, reservas y copias del Detalle no cambian;
  - compatibilidad Tipo + Variante + Modelo, independiente de los insumos y del stock, exigida por el backend al agregar o redefinir un trabajo;
  - carga inicial desde `app/backend/app/datos/catalogo_reparaciones/` con `python -m scripts.catalogo_reparaciones` (validar, generar, proponer y cargar): 3 variantes, 15 Tipos, 7 Tipos + Variante, 27 modelos Apple existentes y 108 compatibilidades; 3 denominaciones Multimarca pendientes de normalizar;
  - Configuración › Tipos de reparación con tabla, búsqueda y filtros, y un detalle en ocho secciones; «+ Trabajo» agrupado por Tipo con sus variantes y solo lo compatible.
  - Detalle en [`catalogo-reparaciones.md`](catalogo-reparaciones.md).
- **Migraciones:** `20261127000100_catalogo_reparaciones.sql`, aditiva; aplicada solo a `rma_validacion` (sin cargar el catálogo). Quedan 15 pendientes para el UAT.
- **`business/`:** sincronizado con `rt-rma-app` `6e423e1`.
- **Pruebas:** backend completo en JSON 2326 pasan y 29 se saltean; PostgreSQL de las 19 suites afectadas 196 de 196 (y 22 de 22 al repetir las de precios); frontend 369 de 369; `ruff`, typecheck, compilación, `validate:all` y `validate:v1.4` en verde. Sin `tests/postgres` completo, E2E ni pasada en navegador ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 9).
- **Falta:** la carga y la validación en `rma_validacion`, los listados de origen y los valores (P-22 a P-25), el QA integral y, con autorización, push, integración y despliegue.

### Alta sin trabajos VAL-19 a VAL-21 en local (26/11/2026)

- **Rama:** `feat/ajustes-funcionales-uat`, commits locales; sin push ni despliegue.
- **Implementado (DEC-AJ-28 a 30):** `66e209d` (backend) y `eaec9aa` (frontend):
  - «Buscar datos» completa lo que trae sin pisar lo cargado a mano;
  - el alta no define trabajos y recibe el equipo con el comprobante de recepción, sin revisión técnica;
  - la Orden queda «Requiere agregar trabajos», con «+ Trabajo» como acción principal;
  - «Solicitar revisión técnica», con motivo, es la única vía al Taller.
  - Detalle en [`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 16.
- **Migraciones:** ninguna nueva (siguen 14 pendientes para el UAT).
- **`business/`:** sincronizado con `rt-rma-app` `0a593ea` en `62c5e51`.
- **Pruebas:** backend completo en JSON 2311 pasan y 29 se saltean (1 adaptada a la regla nueva); PostgreSQL de las suites afectadas 137 de 137; frontend 360 de 360 (sección 16.4).
- **Falta:** la validación manual (sección 16.6), el QA integral y, con autorización, push, integración y despliegue.

### Flujo de ingreso VAL-17 y VAL-18 en local (25/11/2026)

- **Rama:** `feat/ajustes-funcionales-uat`, commits locales; sin push ni despliegue.
- **Implementado (DEC-AJ-26 y 27):** `a6cd847` (backend) y `cf58540` (frontend). «Finalizar la definición» es el botón principal mientras la carga está abierta; en Cliente Externo cierra la carga, emite el comprobante de ingreso (versión nueva si ya había uno), y deja la Orden en la cola con prioridad Normal, todo en una operación idempotente. Detalle en [`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 15.
- **Migraciones:** ninguna nueva (siguen 14 pendientes para el UAT).
- **`business/`:** sincronizado con `rt-rma-app` `403666a` en `dc4191b`.
- **Pruebas:** backend completo en JSON 2307 pasan y 29 se saltean; PostgreSQL de las suites afectadas 126 de 126; frontend 353 de 353 (sección 15.3).
- **Falta:** la validación manual (sección 15.5), decidir P-21 ([`pendientes-producto.md`](pendientes-producto.md)), el QA integral y, con autorización, push, integración y despliegue.

### Correcciones prioritarias VAL-12 a VAL-16 en local (25/11/2026)

- **Rama:** `feat/ajustes-funcionales-uat`, commits locales; sin push ni despliegue.
- **Implementado (DEC-AJ-23 a 25):** `3e373bd` (VAL-15 y VAL-16, backend), `b541a9f` (VAL-15 y VAL-16, frontend), `245f342` (VAL-12, 13 y 14) y `fc234d2` (etapa «Autorización» del progreso). Reglas reemplazadas, implementación, riesgos y validación manual en [`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 14.
- **Migración:** `20261125000100` (origen de la autorización, canal opcional y ACC-REP-086), aditiva, solo local, **pendiente para el UAT**; aplicada a `rma_validacion` sin recrearla. Quedan 56 en el repositorio y 80 tablas; 14 pendientes para el UAT.
- **Permisos:** ninguno nuevo; «Finalizar la definición» en revisión acepta además `DETALLE_DEFINIR_RECEPCION` en Cliente Externo.
- **`business/`:** sincronizado con `rt-rma-app` `677a2db` en `40999ae`.
- **Pruebas:** focalizadas de backend, PostgreSQL y frontend en verde; suite JSON completa con 4 pruebas adaptadas a las reglas nuevas (sección 14.6). No se corrieron `tests/postgres` completo, los E2E ni la validación manual.
- **Falta:** la validación manual (sección 14.8), confirmar P-19 y P-20 ([`pendientes-producto.md`](pendientes-producto.md)), el QA integral y, con autorización, push, integración y despliegue.

### Ajustes funcionales, iteración 3 en local (24 y 25/11/2026)

- **Rama:** `feat/ajustes-funcionales-uat`, commits locales; sin push ni despliegue.
- **Implementado (VAL-01 a VAL-11, DEC-AJ-15 a 22):** `d8ed9d8` (VAL-10), `be2cc63` (VAL-06), `d9c90bf` (VAL-07), `ffff22c` (VAL-02, 03, 04, 05 y 08), `72c6150` (VAL-01), `7adf266` (VAL-09), `fbaee4c` y `aed15c5` (VAL-11). Detalle, permisos, pruebas y limitaciones en [`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 13.
- **Migraciones:** cuatro aditivas más, solo locales, **pendientes para el UAT**: `20261124000700` (ACC-REP-085), `20261124000800` (identificador provisional), `20261124000900` (Orden vinculada a un Producto RT) y `20261124001000` (catálogos administrables). Quedan 55 en el repositorio y 80 tablas; 13 pendientes para el UAT.
- **Permisos:** los `*_GESTIONAR` de tipos, mesas, insumos (con categorías y fabricantes), modelos y proveedores se reemplazan por consultar, crear, editar, desactivar y eliminar por catálogo; Recepción y Coordinación RMA crean tipos, insumos y mesas (sección 13.4).
- **`business/`:** sincronizado con `rt-rma-app` `0a9630d` (`spec/ajustes-funcionales`, local) ([`sincronizacion-funcional.md`](sincronizacion-funcional.md)).
- **Pruebas:** focalizadas en verde y el backend completo en JSON, 2290 pasan y 29 se saltean (sección 13.5). No se corrieron `tests/postgres` completo, los E2E ni la validación manual.
- **Entorno local:** se reinstaló `cffi` para Python 3.11 en el entorno del backend ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-24).
- **Falta:** la validación manual (sección 13.8), confirmar con el negocio la clasificación Simple, Intermedia o Compleja de Gestión RT, el QA integral y, con autorización, push, integración y despliegue.

### Ajustes funcionales del feedback de UAT, iteraciones 1 y 2 en local (23/11/2026)

- **Rama:** `feat/ajustes-funcionales-uat`, desde `mvp-v2` `82ebbb6`, con commits locales; sin push ni despliegue.
- **Plan:** BF-01 a BF-20 en 8 bloques, aprobados; detalle, pruebas y limitaciones en [`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md) (secciones 8, 10 y 11).
- **Iteración 1, implementada en local (bloques 1 a 4):** BF-07, BF-12, BF-17, BF-18, BF-19, BF-20, BF-04, BF-05, BF-06 y BF-08, con DEC-AJ-01 a 09. Commits: bloque 1 `3788aa0` a `8980e52`; bloque 2 `5cf99f9` a `f51ce94`; bloque 3 `0376f34` a `a55b1b8`; bloque 4 `d657ca5` a `89a3e6a`.
- **Iteración 2, implementada en local (bloques 5 a 8):**
  - BF-09: ajuste comercial con reversión, corrección y evidencia (DEC-AJ-10), `a2a896c` a `4e0564f`;
  - BF-15: stock mínimo (DEC-AJ-11), `4c523c4` a `323bdc8`;
  - BF-01 y BF-02: precio por modelo y precio manual (DEC-AJ-12) e importación de precios (DEC-AJ-13), `f3a216b` a `99a339e`;
  - BF-14: clasificación y compatibilidad de insumos, requisitos por tipo y pieza elegida antes de reservar (DEC-AJ-14), `108840e` a `6bf7ea7`;
  - `a04dbaf`: dos expectativas exactas adaptadas a los campos nuevos.
- **Migraciones:** nueve aditivas, solo locales, **pendientes para el UAT**: `20261123000100` a `20261123000300` (iteración 1) y `20261124000100` (ajuste comercial), `20261124000200` (stock mínimo), `20261124000300` (precio por modelo), `20261124000400` (importación de precios), `20261124000500` (clasificación de insumos) y `20261124000600` (requisitos y pieza). Quedan 51 en el repositorio y 80 tablas.
- **Dependencia nueva:** `openpyxl` (planillas `.xlsx` de la importación de precios). El despliegue exige **reconstruir la imagen del backend**; en local, `pip install -e ".[dev,postgres]"`.
- **`business/`:** sincronizado con `rt-rma-app` `2e93e9b` (`spec/ajustes-funcionales`, local), con DEC-AJ-01 a 14 implementadas ([`sincronizacion-funcional.md`](sincronizacion-funcional.md)). Las system actions nuevas `ACC-REP-083` y `ACC-REP-084` constan en la evidencia y no tienen grafo en `traceability/` ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-23). P-04, P-05 y P-07 resueltos; P-08 a P-16, para revisar con el negocio ([`pendientes-producto.md`](pendientes-producto.md)).
- **Pruebas:** focalizadas por bloque, en verde. Cierre de la iteración 2 (coordinación):
  - backend JSON completo: 2262 pasan, 2 fallan y 29 se saltean; las 2 eran aserciones exactas de campos, corregidas en `a04dbaf`, y al repetir esos archivos pasan 48;
  - `ruff check` y `ruff format`: limpios;
  - frontend: typecheck correcto, `npm test` 299 de 299 y build correcto;
  - `npm run validate:all`: en verde;
  - arranque del backend sobre una base PostgreSQL local nueva (`rma_iteracion2`, los 56 SQL, 80 tablas en `rma`) y GET de los endpoints nuevos: 200.
  - **No se corrieron:** `tests/postgres` completo, los E2E ni la validación manual.
- **Falta:** la validación manual de los ocho bloques ([`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 12), el QA integral (suite completa, `tests/postgres` y E2E) y, con autorización, push, integración en `mvp-v2` y despliegue en el UAT.

### Reparación RT etapa 1 + Configuración v2 en UAT (20/11/2026): UAT OPERATIVO

Con autorización: publicación conjunta ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 12 y 12.1). Sin cambios en `main`, producción ni Gestión RT.

- **Integración:** `rt-rma-app` `spec/configuracion-v2` (`aaec62e`, `7fb75cd`) con DEC-CFG-01 a 08 y `business/` sincronizado; P1-16 clasificada (ninguna brecha crítica); `feat/configuracion-v2` publicada y `mvp-v2` por avance rápido a `0b63047`, CI en verde. Correcciones previas: tipos de Productos RT con su propia planilla (`797aced`) y orden binario en el aviso de códigos en conflicto (`0b63047`).
- **Base:** respaldo previo `uat/20261120T032422Z`; `20261119000100`, `20261120000100` y `20261120000200` aplicadas (42 migraciones, 72 tablas, integridad sin problemas, códigos históricos sin cambios).
- **Publicación:** Cloud Run `00042-suw` sin tráfico, probada por su etiqueta, y Vercel `dpl_5deKVVEvDFx1Ez5qG819BDYYTMgK` sin dominio; corte coordinado de 8 s (03:37 UTC); etiqueta quitada; escalado OK.
- **Reparación RT con datos reales (autorizado el 20/11):** origen = copia de la tabla Producto con IMPORTRANGE (GID 0), tipos del catálogo real; sincronización EXITOSA, 104 productos en Reparacion (RMA 94, Fisherton 6, Centro 4); E2E `--datos reales` 26 de 26 y persistencia tras el escalado a cero 1 de 1; los 104 intactos al cierre.
- **E2E:** Configuración v2 128 de 128 (la primera corrida, 120 de 124, falló por un defecto del script: no enviaba `usuario_id` a `/api/work/inbox`; corregido en `6bd3cc8`, sin tocar la aplicación), UX 47 de 47, V1.4 67 de 67 e integral 68 de 68, con línea de base y limpieza selectiva cada uno.
- **Respaldos:** posterior `uat/20261120T124216Z` (`58bxb`, `SHA256SUMS` correcto) y ensayo en la nube `dr8ln`: ENSAYO_RESTAURACION_OK.
- **Riesgos nuevos:** IMEI completos en los registros si se buscan en pantalla (P1-18); datos reales en el UAT (P1-19); textos desactualizados sobre la planilla de prueba (P2-21).

### Configuración v2 (19/11/2026), rama `feat/configuracion-v2`

Con autorización: discovery, diseño aprobado (D1 a D8, DF-1 a DF-5) e implementación de CFG-01 a CFG-08 en fases A a E, solo en local. Sin migraciones en el UAT, sin despliegue, sin cambios en Gestión RT, `main` ni `mvp-v2`. Detalle, decisiones, pruebas y riesgos en [`configuracion-discovery.md`](configuracion-discovery.md), sección 12.

- **Base:**
  - `20261120000100_codigos_automaticos`: una secuencia por prefijo, `rma.siguiente_codigo`, códigos de catálogo inmutables y unicidad sin distinguir mayúsculas;
  - `20261120000200_permisos_operativos`: copia lo configurado de `COMPRAS_GESTIONAR`;
  - siguen siendo 72 tablas.
- **Backend:**
  - altas con código opcional, con 409 y nunca 500 ante un duplicado;
  - permisos de catálogos (al inicio solo de Administración) y de Compras por acción (heredan los roles anteriores);
  - dependencias entre permisos;
  - roles fijos reemplazados por permisos con el mismo valor predeterminado;
  - plazos de garantía que se conservan;
  - plantillas con `visible`.
- **Frontend:**
  - Configuración por funcionalidad, con rutas y permisos por subsección;
  - altas y ediciones en ventana, sin campos de código;
  - Compras por acción, Permisos con dependencias, crear Orden por `ORDEN_CREAR`.
- **Pruebas:**
  - backend sin PostgreSQL: 2022 pasadas (29 salteadas);
  - `tests/postgres`: 569 pasadas;
  - frontend: 197 pruebas y build correcto;
  - compatibilidad con `fd434ef`: 24 de 24;
  - Reparación RT sobre las 42 migraciones: 21 de 21.
- **QA independiente** por fase y QA integral, sin hallazgos bloqueantes ni mayores.
- **Para el UAT:** publicación conjunta con Reparación RT ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 12), con las consultas previas de solo lectura.

### Reparación RT, etapa 1 (19/11/2026), rama `feat/reparacion-rt-etapa1`

Con autorización: implementación completa de la etapa 1 (DEC-RT-01 a 07, BR-REP-050), solo en local. Sin migraciones en el UAT, sin despliegue, sin cambios en Gestión RT, `main` ni `mvp-v2`. Detalle, decisiones y verificación en [`reparacion-rt-discovery.md`](reparacion-rt-discovery.md), sección 10.

- **Backend:** contrato de Producto con la lista permitida y adaptadores `sheets` y `archivo` (`integraciones/gestion_rt`); fusión de la copia (salidas y regresos a Reparación, ausentes, eliminados, IDs repetidos, cambio de identidad, IMEI repetido, protección contra lecturas truncadas); copia `PRODUCTOS_RT` sobre el motor común del bloque C; API `/api/rt-products` con `PRODUCTOS_RT_CONSULTAR` (Recepción, Coordinación RMA y Administración) y `PRODUCTOS_RT_SINCRONIZAR` (Administración).
- **Base:** migración aditiva `20261119000100_productos_rt` (72 tablas); `producto_rt` maestra en los scripts de reinicio y limpieza.
- **Frontend:** sección Reparación RT entre Taller e Inventario; estado de la copia siempre visible, Actualizar solo con permiso, búsqueda, sedes, coincidencias y «los que salieron» en la URL, ficha con coincidencias sugeridas separadas del historial.
- **Pruebas:** suite del backend sin PostgreSQL 1994 aprobadas (29 salteadas); suite completa de `tests/postgres` 543 (542 en la corrida completa y `test_base_local`, que contaba 71 tablas, corregida a 72 y repetida); de ellas, unitarias de Reparación RT 96 y PostgreSQL de Reparación RT 24; frontend 183; ensayo local con procesos reales y el backend publicado `fd434ef` 21 de 21; E2E local 23 de 23 y 1 de 1; recorrido en el navegador también a 390 px.
- **QA independiente:** sin hallazgos mayores; los 5 menores y 6 observaciones, corregidos con su prueba; riesgos restantes en [`reparacion-rt-discovery.md`](reparacion-rt-discovery.md), sección 10.
- **Para el UAT falta:** la planilla de prueba (B3) y el formato real de las columnas (B4). Procedimiento en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 11.

### Bloque C en UAT, C8 (18/11/2026): aprobado

Procedimiento de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 10, con autorización; resultado paso por paso en la sección 10.1. Sin cambios en producción, `main`, Gestión RT ni Vercel.

- **Integración:** `rt-rma-app` `spec/reparacion-rt` `168618a` publicada; `business/` sincronizado (`fd434ef`); `feat/persistencia-catalogos` publicada e integrada en `mvp-v2` por avance rápido. CI en verde en las dos ramas.
- **Base:** respaldo previo `uat/20261118T034246Z`; las dos migraciones aplicadas (39 migraciones, 71 tablas, integridad vacía, permisos de `rma_backend` como en el diseño) y subidas a `_herramientas/migraciones/`.
- **Backend:** `rt-rma-uat-api-00039-sen`, probada sin tráfico por la etiqueta `c-fd434ef`, con el 100 % desde las 03:52:59 UTC, sin etiquetas y con mínimo 0 (`verificar_escalado_uat.py` OK).
- **Persistencia:** sincronización `SINC-b535ab2598aa` EXITOSA desde el catálogo de Ventas vigente (1489 productos `IPHONE USADOS`, 1487 elegibles); después de 0 instancias y un arranque en frío, la misma copia y la misma última exitosa (RESULTADO: OK).
- **E2E:** UX 47 de 47, V1.4 67 de 67 e integral 68 de 68, cada uno con su línea de base y limpieza selectiva. La primera corrida del integral falló (60 de 65) porque BAT-IP14 se había pasado a control por lote a mano ese día; se limpió, se volvió a `SIN_LOTE` con su registro de auditoría y se repitió con una línea de base nueva.
- **Estado final del UAT:** las 6 Órdenes ficticias previas (`OR-000001` a `OR-000006`, creadas a mano), BAT-IP14 9/0 sin lote, Transferencia 2 %, copia del catálogo con 1489 productos y 1 intento, integridad vacía, sin esquemas temporales.
- **Respaldos:** posterior `uat/20261118T221558Z` (39 migraciones, 71 tablas); ensayo de restauración en la nube `rt-rma-respaldo-db-8c7hq`: ENSAYO_RESTAURACION_OK.
- **Vuelta atrás:** `update-traffic --to-revisions rt-rma-uat-api-00036-jis=100`; las migraciones quedan (son aditivas).

### Optimización de costos del backend del UAT (16/11/2026)

Con autorización, sin tocar Supabase, Vercel, los Jobs de respaldo, Scheduler, Gestión RT, producción ni `main`, y sin borrar revisiones ni imágenes. Procedimiento, mediciones y regla vigente en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 9.

- **Antes:** todas las revisiones con mínimo 1 instancia (a nivel revisión; el servicio sin mínimo) y seis referenciadas: `00033-fah` con el 100 % y cinco etiquetas viejas. Seis instancias inactivas todo el día.
- **Cambios:**
  - se quitaron las seis etiquetas;
  - mínimo 0 en el servicio;
  - revisión `00036-jis` con mínimo 0: la misma imagen (`sha256:dcc2f58d…`) y la misma configuración que `00033-fah`, creada sin tráfico y probada por una etiqueta temporal, que después se quitó. Fue la única revisión nueva, indispensable porque el mínimo de una revisión es inmutable.
- **Después:**
  - tráfico 100 % en `00036-jis`, sin etiquetas;
  - 22 revisiones disponibles para volver atrás por su nombre;
  - las seis revisiones referenciadas antes, en 0 instancias;
  - `00036-jis` apagó su última instancia 15 minutos después de la última solicitud;
  - arranque en frío de `/health` en 6,8 s;
  - `/health` 200, 401 sin token, `/docs` 404 y CORS solo del frontend, igual que antes.
- **Control nuevo:** [`verificar_escalado_uat.py`](../supabase/scripts/validacion_uat/verificar_escalado_uat.py), de solo lectura, después de cada publicación: OK.
- **Ahorro estimado** (no es dato de facturación): unos USD 1,8 a 2,7 por día frente a las seis instancias inactivas.

### Despliegue de la iteración de UX de Recepción en UAT (16/11/2026)

Procedimiento de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 8, con autorización. Sin cambios en producción, `main`, Gestión RT ni DC12.

- **Ajustes previos en `mvp-v2`:** `582d1bc` (el comprobante de autorización rotula el texto único como «Observaciones del equipo»; los documentos anteriores siguen con «Falla declarada») y `677dbb1` (E2E comercial `probar_ux_recepcion.py`, 43 de 43 en local, y ensayo local del despliegue `ensayar_despliegue_ux.py`, 48 de 48, que incluye el backend anterior sobre las 37 migraciones). CI en verde.
- **Preflight:** tráfico 100 % en `00031-ror`, plantilla de 14 variables sin `RMA_TIPO_EQUIPO_CAMPO`; Vercel en `dpl_7Zo4…`; São Paulo con 35 migraciones, `OR-000001` (1 documento, 5 fotos en el bucket), BAT-IP14 10/0 conciliado, 4 usuarios vinculados, 0 Tipos de Equipo.
- **Respaldo previo:** `rt-rma-respaldo-db-bkgjw`, copia `uat/20261116T184846Z` (`SHA256SUMS` correcto; 35 migraciones; `OR-000001` con su documento y sus 5 fotos; Auth).
- **Migraciones:** el `db push --dry-run` listó solo las dos previstas; aplicadas. Después: 37 migraciones, 69 tablas y 8 vistas, Transferencia 2 %, `rma_backend` sin UPDATE sobre el reparto del recargo, `anon` y `authenticated` sin acceso, integridad sin problemas, huella de `OR-000001` y de los catálogos idéntica; `00031-ror` siguió respondiendo. Las dos subidas a `_herramientas/migraciones/` (37, MD5 iguales).
- **Backend:** `rt-rma-uat-api-00033-fah`, etiqueta `ux-677dbb1`, desde una exportación limpia de `677dbb1`, plantilla heredada. Por la etiqueta: `/health` 200, `/docs` 404, 401 sin token y con token inválido (también en medios de pago, administración, compras y lotes), CORS solo del frontend; registros sin errores ni credenciales.
- **Frontend:** `dpl_Agpv37uP5wG8uXM3rsUaHQLLbpxB` (`vercel deploy --prod --skip-domain` desde la misma exportación; `.env.local` de `vercel link` borrado antes de construir).
- **Publicación:** tráfico 100 % a `00033-fah` y `vercel promote` a las 18:54 UTC. El bundle apunta a São Paulo, solo con la clave publicable (las apariciones de `sb_secret_` y `service_role` son la guarda que las rechaza) y con las pantallas nuevas.
- **E2E, cada uno con su línea de base y limpieza selectiva (ensayo y aplicada):**
  - `probar_ux_recepcion.py`: **47 de 47** (43 del E2E y 4 sesiones). La limpieza borró, además, un intento de WhatsApp registrado a mano sobre `OR-000001` durante la prueba: la limpieza no distingue actividad manual sobre una Orden conservada. Sin consecuencias, el UAT es solo de datos ficticios;
  - `probar_macro_v14.py`: el primer intento no escribió nada (había `OR-000002`, creada a mano desde la pantalla, y `OR-000001` se había cancelado a mano). Con autorización, `OR-000002` se borró con un borrado dirigido con ensayo (8 tablas, nada más; `OR-000001` intacta, integridad vacía) y la línea de base se regeneró. Después: **67 de 67**;
  - `probar_macro_integral.py`: **68 de 68**.
- **Estado final:** solo `OR-000001` (cancelada), sin pagos, devoluciones, compras, reclamos, comunicaciones ni lotes; BAT-IP14 10/0 conciliado y sin lote; integridad vacía; 37 migraciones; los 4 usuarios con sus roles; Transferencia 2 %; DC12 sin tipos; próxima Orden `OR-000002`; sin esquemas temporales. Sin 5xx en `00033-fah`.
- **Respaldo posterior:** `rt-rma-respaldo-db-9rrlp`, copia `uat/20261116T220226Z` (37 migraciones, 69 tablas); ensayo de restauración en la nube `rt-rma-respaldo-db-lwn9t`: ENSAYO_RESTAURACION_OK (37 migraciones, 69 tablas con sus conteos, integridad, secuencias y 4 cuentas).
- **Vuelta atrás:** `00031-ror` + `dpl_7Zo4…`, ensayada sobre las 37 migraciones.

### Cierre de la iteración de UX de Recepción (16/11/2026), `feat/ux-recepcion`

Decisiones aprobadas ABI-45 (DEC-UX-13) y ABI-44 (DEC-UX-14) y revisión de UX-03 y UX-04 ([`ux-recepcion.md`](ux-recepcion.md), sección 6). Autorizados commits, publicación e integración en `mvp-v2`; sin despliegues, migraciones remotas ni cambios en el UAT (sigue en `00031-ror`, `dpl_7Zo4…` y 35 migraciones), en Gestión RT, en `main` ni en DC12.

- **Commits:** `3c96320` (recargo repartido y devuelto, marca de UX-03, alta atómica, migración `20261116000200`), `0a4c5ad` (frontend) y el de documentación y sincronización. En `rt-rma-app`, `ebd0840` (DEC-UX-13 y 14, ABI-44 y 45 cerrados, DEC-UX-03 y 04 revisadas, BR-REP-017, 038 y 046, VAR-REP-030 y 031), publicado.
- **Pruebas:** backend JSON 1852 pasaron y 29 omitidas en la corrida completa, con 2 fallas: dos expectativas exactas que no incluían los campos nuevos (observaciones_unificadas y recargo, con sus valores por defecto); ajustadas, su archivo pasa 25 de 25; `tests/postgres` completa 473 de 473; `ruff check` y `ruff format --check` sin observaciones; frontend `tsc` sin errores, 167 de 167 pruebas y build correcto; `npm run validate:all` y `validate:v1.4` en verde; copia funcional verificada contra `ebd0840`; búsqueda de credenciales sin hallazgos.
- **Navegador:** cobro por transferencia con vista previa, comprobante de cobro con los importes finales (81.600 y 122.400, total cobrado 204.000, sin línea de recargo), devolución de 120.000 + 2.400 y PDF de ingreso con el texto único, contra un PostgreSQL local aislado con datos ficticios.
- **Pendiente:** el despliegue en UAT (con autorización), ABI-43 y, en la pasada manual (P2-17), el diálogo real de impresión y el desborde previo de «Pendientes» a 390 px.

### Iteración de UX de Recepción (16/11/2026), rama `feat/ux-recepcion`

Mejoras aprobadas UX-01 a UX-12 sobre `mvp-v2` `614d167`. Diseño, implementación y recorrido en navegador: [`ux-recepcion.md`](ux-recepcion.md). Sin push, merge, PR, despliegues, migraciones remotas ni cambios en Gestión RT; DC12 sigue desactivada.

- **Commits:** `b39daea` (UX-08 backend y migración), `d0f7868` (UX-02, 03 y 06 en el comprobante), `864c599` (frontend UX-02 a 12), `d9803fa` (ajuste de UX-11) y el de documentación y sincronización.
- **Especificación:** DEC-UX-01 a 12 y ABI-43 a 45 en `rt-rma-app` `a6ce997` (rama `spec/ux-recepcion`, local); BR-REP-017, 022, 046 y 048 actualizadas; `business/` exportado con el procedimiento oficial y verificado contra la fuente; discrepancias al día (DEC-UX-01 sin implementar, DEC-UX-08 parcial).
- **Migración:** `20261116000100_recargos_medio_pago.sql`, aditiva, solo local ([`postgresql/diseno-fisico.md`](postgresql/diseno-fisico.md)). Con ella son 36; el esquema sigue en 69 tablas y 8 vistas.
- **Pruebas:** backend JSON 1826 pasaron y 29 omitidas; `tests/postgres` completa: 469 pasaron, sin omitidas ni fallas; `ruff check` sin observaciones; frontend `tsc` sin errores, 162 de 162 pruebas y build correcto; `npm run validate:all` y `validate:v1.4` de `rt-rma-app` en verde; búsqueda de credenciales sin hallazgos.
- **Navegador:** recorrido completo contra un PostgreSQL local aislado con datos ficticios ([`ux-recepcion.md`](ux-recepcion.md), sección 5).
- **Pendiente:** ABI-43 (exportación de Ventas para los modelos que faltan), ABI-44 y ABI-45 (recargo en devoluciones y comprobantes), y en la pasada manual (P2-17) el diálogo real de impresión y un desborde horizontal previo de «Pendientes» a 390 px.

### Despliegue de la macroiteración integral en UAT (16/11/2026)

Procedimiento de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 7, ejecutado completo con autorización (7.2 aparte; 7.3 a 7.7 continuas). Sin cambios de código funcional, en `main`, en Gestión RT ni en DC12.

- **Preflight (7.1):** `mvp-v2` en `9176921` con CI en verde; `business/` igual a `9854046`; tráfico 100 % en `00029-kay`, plantilla de 14 variables sin `RMA_TIPO_EQUIPO_CAMPO`; Vercel `dpl_CRXZ…`, sin vínculo con Git; São Paulo con 23 migraciones, `OR-000001` (EN_COLA, 1 documento, 5 fotos, todas en el bucket) y BAT-IP14 10/0; respaldos diarios correctos. `probar_entornos.py` OK. El largo mínimo de contraseña de Supabase Auth estaba en 6: la persona responsable lo subió a 10 (las cuatro contraseñas cumplen), cerrando P1-11 para São Paulo.
- **Respaldo previo (7.2):** ejecución `rt-rma-respaldo-db-5xtvh`, copia `uat/20261116T003920Z` (23 migraciones; `OR-000001`, su documento y sus 5 fotos; `SHA256SUMS` correcto). Fotos de `OR-000001` copiadas a `gs://rt-rma-uat-respaldos/resguardo/OR-000001/20261116T004025Z/` (5, mismo tamaño, MD5 y CRC32C; originales sin cambios; retención de 30 días).
- **Migraciones (7.3):** el dry-run listó solo las 12 previstas; aplicadas el 16/11 de 00:52:12 a 00:52:20 UTC. Después: 35 migraciones, 69 tablas y 8 vistas, integridad vacía, todo SIN_LOTE, 0 lotes y 0 Tipos de Equipo; permisos sin cambios (`rma_backend`, `rma_api`, `anon`, `authenticated`, `service_role`, `rma_respaldo`). La huella de `OR-000001` y de las tablas compartidas, idéntica. `00029-kay` siguió respondiendo. Las 12 migraciones subidas a `_herramientas/migraciones/` (35, MD5 iguales); ensayo de restauración en la nube `rt-rma-respaldo-db-6k89g`: OK.
- **Backend (7.4):** `rt-rma-uat-api-00031-ror`, etiqueta `mi-9176921`, imagen desde una exportación limpia de `9176921`, plantilla heredada (14 variables, `rma-uat-sp-database-url:1`, `RMA_AUTH_MODO=supabase`, sin `RMA_TIPO_EQUIPO_CAMPO`). Por la etiqueta: `/health` 200, 401 sin token y con token inválido (también en compras, administración y lotes), `/docs` 404, CORS solo del frontend, registros sin errores; `probar_entornos.py` contra la etiqueta: OK.
- **Frontend (7.5):** `dpl_7Zo4UDKAcsUBnHfPf63L2QtU3d3e` (`vercel deploy --prod --skip-domain` desde una exportación limpia de `9176921`, vinculada al proyecto `rt-rma-uat`), build con `tsc` y `vite` sin errores (`index-BTH650Am.js`).
- **Publicación (7.6):** tráfico 100 % a `00031-ror` a las 01:31:43 UTC y `vercel promote` a las 01:31:52. El bundle público apunta a São Paulo y al mismo servicio de Cloud Run, solo con la clave publicable y con las rutas nuevas.
- **E2E (7.7), con las cuatro cuentas y datos ficticios, cada suite con su línea de base y limpieza selectiva:**
  - `probar_macro_v14.py --ordenes-previas OR-000001`: **67 de 67** (OR-000002 a 008). Limpieza: ensayo OK y aplicada; 7 Órdenes ficticias borradas, `OR-000001` conservada;
  - `probar_macro_integral.py --ordenes-previas OR-000001`: **68 de 68**, 9 escenarios (DC12 inactiva, roles y permisos, desperdicio y devolución, compras con recepciones parciales e idempotencia, lotes, catálogos, identidad, garantías y comunicaciones; los dos últimos agregados en `e20a37b` y ensayados antes en local). Limpieza: ensayo OK y aplicada; 9 Órdenes ficticias borradas con su compra, recepciones, reclamo, Orden de garantía, pagos y comunicación; `OR-000001` conservada;
  - en las dos limpiezas: ninguna foto nueva en el bucket; las secuencias volvieron a su valor (próxima `OR-000002`).
- **Estado final:** la huella completa (`OR-000001` con su cliente, equipo, Detalle, versiones, recepción, documento, fotos y eventos, más las acciones y el libro de inventario) es idéntica a la tomada antes de migrar; BAT-IP14 10/0 conciliado y SIN_LOTE; integridad vacía; 4 usuarios vinculados; sin esquemas temporales; único residuo, el «Proveedor Ficticio E2E», inactivo (no admite borrado). Las 5 fotos con sus MD5 originales. Registros de `00031-ror` sin errores ni 5xx ni credenciales (los 403 y 409 son los rechazos que los E2E comprueban).
- **Respaldo posterior:** `rt-rma-respaldo-db-5p29r`, copia `uat/20261116T014847Z` (35 migraciones, 69 tablas, `OR-000001` completa); ensayo de restauración en la nube `rt-rma-respaldo-db-bdgd5`: OK (69 tablas, secuencias y 4 cuentas).
- **Vuelta atrás:** `00029-kay` + `dpl_CRXZ…`. Los tres controles de P1-15 en cero al cierre.

### Preflight del despliegue integral y limpieza selectiva del E2E (15/11/2026), commits locales sobre `6b05266`

- **Preflight, solo lectura, sobre `mvp-v2` en `6b05266`:**
  - CI cubre el código a publicar y `business/` es igual a `9854046`;
  - tráfico 100 % en `00029-kay`; Vercel en `dpl_CRXZ…`, desconectado;
  - São Paulo con 23 migraciones, y las 12 pendientes son las de la sección 7.3;
  - BAT-IP14 10/0, conciliado;
  - respaldos diarios correctos (último `uat/20261115T060018Z`, con 23 migraciones).
- **Hallazgo:** São Paulo tiene **`OR-000001`**, creada por `RECEP-001` el 13/11/2026 a las 20:30 UTC. Está abierta (`EN_COLA`), con 5 fotos en el bucket, y no está documentada; el cliente no tiene la marca de prueba. Se conserva.
- **Corregido:** `03_verificar.sql` corre con 23 y con 35 migraciones. Los E2E, `probar_entornos.py` y `validar_uat.ps1` aceptan `--ordenes-previas`. El reporte del E2E V1.4 compara contra el estado inicial.
- **Limpieza nueva:** `05_linea_base_e2e.sql` y `06_limpiar_e2e.sql` borran solo lo que crea cada E2E y conservan las Órdenes, fotos y documentos previos.
- **Ensayado en local:** `ensayar_limpieza_e2e.py`, 38 de 38. Pruebas nuevas en `test_scripts_reinicio_uat.py` y `tests/postgres/test_reinicio_clasificacion.py`.
- Detalle en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 7.1 y 7.7.

### Preparación del despliegue de la macroiteración integral (15/11/2026), rama `prep/despliegue-macro-integral`

Commits `31f927c`, `42f69c8` y `16796ee` sobre `mvp-v2` (`6feb6fe`), publicados e integrados por avance rápido (`mvp-v2` en `16796ee`): los cinco workflows en verde sobre la rama (disparados a mano: `prep/**` no los dispara por push) y los pertinentes en `mvp-v2`. Sin cambios en Cloud Run, Vercel, Supabase ni GCP: la API pública sigue sin las rutas nuevas (`/api/purchases/status` 404), el bundle publicado no tiene las de Compras ni lotes, y GitHub no registra despliegues desde el 11/11. Decisión aprobada: **DC12 queda inactiva hasta resolver ABI-42** (`RMA_TIPO_EQUIPO_CAMPO` sin configurar) y no impide publicar lo demás.

- **Estado real verificado:** `mvp-v2` local y remoto en `6feb6fe`, CI en verde; `rt-rma-app` `spec/macro-integral` en `9854046`; las 23 migraciones de São Paulo idénticas entre el código publicado (`5c6137e`) y `mvp-v2`, y las 12 nuevas solo se agregan. La app de `ce37c78` es idéntica a `5c6137e` y trae el E2E V1.4: se usó como «versión publicada» en el ensayo.
- **Ensayo local del despliegue** ([`ensayar_migracion_integral.py`](../supabase/scripts/validacion_uat/ensayar_migracion_integral.py), PostgreSQL 17, rol de la API miembro de `rma_backend`, **56 de 56**):
  1. base con las 23 migraciones, cargas, historial de migraciones y Auth mínimo con las 4 cuentas;
  2. datos con el código publicado: E2E V1.4 (sus 7 escenarios) y además una reserva abierta (Ejecución iniciada), un consumo, una cancelación y una entrega;
  3. las 12 migraciones: libro de inventario, stock físico y reservado idénticos; de las 47 tablas anteriores solo crecen los catálogos que siembran las migraciones; todo SIN_LOTE, 0 lotes, 0 Tipos de Equipo; integridad vacía; `rma_backend` lee las 69 tablas;
  4. código nuevo con DC12 sin configurar: las Órdenes anteriores se leen igual (estado, Detalles, historial); E2E de la macroiteración integral; la reserva abierta antes de migrar se consume; lotes, series (incompletas rechazadas), compra recibida, dos recepciones concurrentes (una entra, la otra 409), ingreso idempotente, un usuario con dos roles y un descuento por Detalle; integridad vacía;
  5. vuelta atrás a la versión publicada: tres incompatibilidades medidas con su causa exacta (abajo); sin ellas lee las 15 Órdenes y escribe; con el reinicio y un rol por usuario, lee, escribe e integridad vacía; el reinicio aplicado y su restauración (`02_restaurar.sql`) devuelven todas las tablas;
  6. regreso al código nuevo: todas las Órdenes, también las escritas por la versión anterior;
  7. `ensayar_restauracion.sh` (el script del Job) con las 35 migraciones y un rol como `rma_respaldo`: **ENSAYO_RESTAURACION_OK**;
  8. `01_reiniciar.sql` en ensayo: todas las tablas clasificadas, integridad vacía.
- **Corregido (`31f927c`):** con una línea de solo desperdicio (`cantidad_utilizada` en 0) la versión publicada no podía cargar esa Orden y fallaba el listado completo. `cantidad_utilizada` vuelve a ser todo lo que salió (utilizado más desperdicio, siempre mayor que cero) y la aplicación resta el desperdicio al leer; la migración `20261113000900` (no aplicada en ninguna base remota) conserva la restricción original. Sin cambios de dominio ni de API.
- **Incompatibilidades que quedan para la vuelta atrás** (P1-15; procedimiento en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 7.8): un movimiento DESPERDICIO (la versión publicada no conoce el tipo), un usuario con varios roles y los ingresos de un insumo por lote. En el UAT, con datos ficticios: reinicio y un rol por usuario antes de volver.
- **Contratos:** ninguna ruta ni campo de la API publicada desaparece (89 rutas → 146; solo agrega `roles` y `permisos` en respuestas). Ninguna variable nueva obligatoria: `RMA_TIPO_EQUIPO_CAMPO` es opcional y queda sin configurar; las 5 `VITE_*` no cambian.
- **Preparado:** procedimiento de publicación y vuelta atrás ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 7); respaldos sin cambios de scripts, solo subir las 12 migraciones al aplicarlas ([`RESPALDOS.md`](RESPALDOS.md), sección 6); reinicio del UAT con las 22 tablas nuevas clasificadas; E2E [`probar_macro_integral.py`](../supabase/scripts/validacion_uat/probar_macro_integral.py); [checklist de seguridad](CHECKLIST_SEGURIDAD_DESPLIEGUE.md) con lo verificado en local.
- **Pruebas:** `tests/postgres` completa sobre `42f69c8`: **461 pasan, 0 fallan**; las 141 de lotes, migración del stock, órdenes, reservas, compras, base y rol mínimo, después de la corrección; `ruff` sin errores. Frontend sin cambios desde `6feb6fe` (CI en verde): no se repitió.

### Macroiteración integral (13 a 15/11/2026), rama `feat/macro-integral`

Commits sobre `ce37c78`, publicados e integrados en `mvp-v2` por avance rápido el 15/11/2026 (`63697fb`, cinco workflows en verde en la rama y en `mvp-v2`); sin despliegue ni migraciones remotas, `main` sin cambios. Especificación: `rt-rma-app` `spec/macro-integral`, con las decisiones en `4556263`, su estado de implementación en `99c69e8` y `3ac91ea` y DEC-MI-16 en `9854046`, sincronizada en `business/` (`9854046ea54aa28dc2a9ab6dfe73721b168d97af`). Contratos (API, permisos, garantías de integridad): [`contratos-macro-integral.md`](contratos-macro-integral.md). Diferencias con la baseline: [`discrepancias-baseline-v1.4.md`](../traceability/discrepancias-baseline-v1.4.md), sección I.

- **Roles y permisos (DEC-MI-12, DC27A, `c47903e`):** varios roles por usuario; catálogo de permisos con los roles de siempre como predeterminados, configurable desde Configuración (Usuarios y roles, Permisos), con auditoría; el historial registra el rol habilitante; nunca queda el sistema sin un Administrador.
- **Comercial (DEC-MI-03, DC09, `85f42cf`):** ajuste por Orden o por Detalle, sin prorrateo; por debajo de lo cobrado deja saldo a favor y la entrega exige devolverlo.
- **Garantías (DEC-MI-01, 05 y 07, `cc46121`, `7a79d97`):** plazos por Tipo con y sin check-in y política RMA; check-in corregible con motivo; corrección del ingreso con motivo y valores anteriores y nuevos.
- **Reclamos (DEC-MI-02, `75948ac`):** reclamo rechazado como registro propio y continuación paga vinculada, sin duplicados; consulta para Recepción, Coordinación y Administración.
- **Motivos, parámetros y retiro demorado (DEC-MI-15, 14 y 13, `ac7a56d`):** catálogos de motivos de cancelación e interrupción («Otro» con descripción); PLAZO_RETIRO_DIAS = 30; bandeja y alerta de retiro demorado con seguimientos; nunca cierra.
- **Comunicaciones (DEC-MI-08, `b4dd52c`, `dc06b0a`):** cinco plantillas editables por Administración; el mensaje se edita antes de abrir WhatsApp; se registran el intento y la confirmación manual, nunca «entregado» ni «leído»; consentimiento por finalidad y canal como historial.
- **Firmas (DEC-MI-06, `6a199dc`):** opcionales, en pantalla o foto del papel firmado, ligadas al documento emitido; también con la Orden entregada.
- **Identidad del equipo (DEC-MI-11, `c4ca1fd`):** por IMEI y después serie, sin similitud; Recepción elige o «Ninguno» al ingresar; historial por identidad; corrección con motivo.
- **Insumos (DEC-MI-13, `5c0536d`):** alta y edición auditadas; el código no cambia y el stock solo con movimientos.
- **Lotes, series y desperdicio (DEC-MI-10, `8699dbd`):** control por insumo (sin lote, por lote o por serie); el libro de inventario es la única fuente: el saldo de cada lote y el «stock sin lote identificado» salen de sus movimientos y la disponibilidad sigue siendo una por insumo. Desperdicio al cerrar la Ejecución (cierra la reserva como el consumo) y devolución al stock de lo consumido, al mismo lote. Transición aditiva: todo insumo existente queda «sin lote»; al pasarlo a lote o serie, su stock queda como «sin lote identificado», sin inventar lotes históricos. El trigger del libro impide saldos negativos con el insumo bloqueado.
- **Compras (DEC-MI-09, `3434453`, solo PostgreSQL):** proveedores, solicitud manual o sugerida por faltante, Orden de Compra sin aprobación (registra quién la crea y quién la confirma), recepciones parciales y múltiples con pedido, recibido y pendiente; cada línea recibida ingresa stock (con lote o serie si corresponde) y guarda el costo real; último costo como referencia y precio del insumo configurable. Sin contabilidad ni pagos.
- **Checklist de recepción (DC12 y DEC-MI-16, `c8cd64f`, `ef79e45`):** los Tipos de Equipo son una copia de solo lectura del catálogo de Ventas de Gestión RT, leída con el origen que ya existía (`integraciones/catalogo`, mismo puerto y credencial), fuera de la transacción y sin borrar; Administración no crea ni edita tipos, configura las preguntas con vigencia y orden; Recepción elige un tipo vigente, la Orden conserva identificador y descripción y un cambio del catálogo no altera lo registrado; advertencia de información faltante que no bloquea. **Dependencia pendiente (ABI-42):** la tabla de Ventas que RMA lee (`raw_TipoProducto`) no tiene una entidad Tipo de Equipo y ninguna columna equivale sin ambigüedad (`tp_categoria` mezcla marca y tipo; `tp_subcat_1` y `tp_gp` incluyen nuevo/usado). `RMA_TIPO_EQUIPO_CAMPO` queda vacía: no hay tipos y el checklist no se ofrece ni se pide. Migración aditiva `20261115000100`.
- **Consultas configurables (DC27B, `c973bb0`):** consulta de Órdenes e inventario como permisos, con todos los roles por defecto (sin acceso nuevo ni quitado).
- **Trazabilidad:** decisión → commit en el registro de `rt-rma-app` (`9854046`) y en las secciones C e I de las discrepancias; grafo [`traceability/macro-integral.yaml`](../traceability/macro-integral.yaml) (238 elementos y 393 vínculos).
- **Migraciones aditivas, solo locales:** `20261113000100` a `20261115000100` ([`diseno-fisico.md`](postgresql/diseno-fisico.md), sección 3); el esquema queda en 69 tablas y 8 vistas. Ninguna aplicada en Supabase.
- **Migración del stock existente (15/11/2026):** [`test_migracion_stock_lotes.py`](../app/backend/tests/postgres/test_migracion_stock_lotes.py) arma una base con las migraciones anteriores a `20261113000900`, carga ingresos, reservas abiertas y cerradas, consumo, liberación y ajuste, y aplica 0900 en adelante: físico, reservado y cada movimiento del libro quedan idénticos, ningún lote inventado, todo SIN_LOTE, `verificar_integridad()` vacío; las reservas abiertas antes de migrar se consumen o se cierran por desperdicio después y no se cierran dos veces; al pasar a LOTE el stock previo queda «sin lote identificado».
- **Cierre de QA (15/11/2026, sobre `ef79e45`):** JSON **1800 pasan, 0 fallan** (29 omitidas); `tests/postgres` completa: **461 pasan, 0 fallan**; con el rol mínimo `rma_backend`, 30 de 30 (el «48 de 48» anterior no correspondía a ese archivo); seguridad con sesión real (nadie se asigna administración ni actúa en nombre de otro, compras, costos, roles, permisos y la copia del catálogo solo con su permiso, consultar no habilita escribir, nunca sin Administrador); `ruff` sin errores; frontend: typecheck, 150 tests (16 nuevos de Compras, recepciones parciales, lotes, checklist, roles y permisos) y build; `validate:all`, `validate:discrepancies`, `verify:functional-copy:source` y `validate:v1.4` de `rt-rma-app` en verde; búsqueda de secretos limpia. Navegador sobre PostgreSQL local con catálogo ficticio en CSV: actualización de tipos desde Ventas (el tipo creado a mano antes queda no vigente), preguntas con orden, checklist en la Orden recuperado al recargar, cambio del catálogo sin alterar la Orden y auditoría; recepción que supera lo pendiente bloqueada y OC completada con lote; Usuarios y roles no deja guardar sin Administrador.
- **QA anterior (14/11/2026):** JSON 1797 pasan, 0 fallan (29 omitidas; la única falla de la corrida completa era la prueba de arquitectura que prohíbe el nombre `proveedor` en una transacción, corregida en `96410ce` sin cambiar la prueba); `tests/postgres` completa sobre `3ed3252`: **453 pasan, 0 fallan**; las pruebas PostgreSQL de lotes, compras, checklist, insumos e identidad también corren con el rol mínimo `rma_backend`; `ruff` sin errores; frontend: typecheck, 134 tests y build (las pantallas nuevas no tienen pruebas unitarias propias: las cubre el recorrido en el navegador); `validate:all` en verde; búsqueda de secretos limpia. Recorrido en el navegador sobre PostgreSQL local con datos ficticios: proveedor, insumo con lote, solicitud → OC → confirmación → recepción parcial 2 de 3 con lote y costo distinto (la OC queda PARCIAL), saldo del lote en Inventario, checklist y advertencia de faltantes en la Orden, WhatsApp asistido, permisos nuevos y auditoría.
- **Pruebas anteriores (13/11/2026):** JSON 1790 pasan, 0 fallan (29 omitidas); `tests/postgres` completa: 433 pasan y 1 falla (la prueba de contrato que esperaba que dos roles fueran un error, anterior a DEC-MI-12; corregida en `19ee96c`, su archivo pasa 35 de 35); las pruebas de PostgreSQL de la macroiteración también corren con el rol mínimo `rma_backend`; `ruff` sin errores; frontend: typecheck, 134 tests y build; `validate:all`, `validate:discrepancies` y `validate:v1.4` de `rt-rma-app` en verde; copia de `business/` verificada contra `99c69e8`; búsqueda de secretos limpia.
- **Revisión en el navegador** (datos ficticios, JSON local): alta con búsqueda de identidad, identidad e historial en la Orden, mensaje preparado, editado, intento registrado (sin llegar a WhatsApp: el pedido se bloqueó), confirmación manual, revocación del consentimiento operativo que impide preparar otro envío, y las pestañas nuevas de Configuración en solo lectura. Encontró las plantillas sin tildes (corregido en `dc06b0a`). Los clics del navegador automatizado dejaron de responder después de que la máquina se suspendió; se usaron eventos del DOM.

### Validación autenticada y E2E de la macroiteración en UAT (12/11/2026)

Procedimiento y scripts: [`supabase/scripts/validacion_uat/`](../supabase/scripts/validacion_uat/README.md). Ejecutados por la persona responsable (contraseñas sin eco) contra la API pública (`00029-kay`) y São Paulo.

- **Antes:**
  - 0 Órdenes, 0 cambios de configuración y BAT-IP14 10/0;
  - catálogos TR-001 (80 000), TR-002 (120 000) y TR-OTROS, y EST-001 con TR-001 y TR-002;
  - 4 usuarios vinculados a 4 cuentas de Auth y secuencia de Órdenes sin usar;
  - último respaldo `uat/20261112T151635Z`.
- **Ensayo previo:** el script E2E y la limpieza se ensayaron completos sobre PostgreSQL local con las mismas semillas: 60 de 60 comprobaciones, y la limpieza (y su vuelta atrás) correcta.
- **Paso 1, `probar_entornos.py`: OK.**
  - Inicio de sesión en Oregón y en São Paulo.
  - El token de cada proyecto entra solo en su revisión (401 en la otra), y `/api/me` es ADMIN-001.
  - Usuarios, tipos de reparación, estaciones, medios de pago, Inicio y Taller responden 200, con 0 Órdenes y BAT-IP14 10 disponibles.
  - El script apuntaba a la etiqueta `saopaulo---`, que ya no existe: ahora usa la API pública por defecto (`--api-sao-paulo`, `--sin-oregon`).
- **Paso 2, `medir_api.py`: no corrió.** El inicio de sesión respondió HTTP 400 (credenciales inválidas), probablemente por la contraseña tipeada: la misma cuenta inició sesión en los pasos 1 y 3. Solo mide tiempos; las lecturas quedaron cubiertas por el paso 1. Pendiente de repetir.
- **Paso 3, `probar_macro_v14.py`: 67 de 67 OK**, con las cuatro cuentas (sesión y `/api/me` de cada una):
  1. **Evaluación obligatoria:**
     - el trabajo de Recepción exige evaluación: se ofrece EVALUAR y no INICIAR, e iniciar sin evaluación es rechazado;
     - Recepción no puede evaluar;
     - el CONFIRMADO del técnico titular no reserva ni consume;
     - historial 182 → 183 → 184 → 128;
     - después se inicia con reserva y al completar se consume.
  2. **Adicionales:**
     - desde la evaluación y durante la ejecución, sin interrumpirla; nacen pendientes del cliente;
     - Recepción no puede registrarlos.
  3. **Redefinición en la evaluación** (VAR-REP-019): sin Tipo o sin motivo es rechazada. Queda v2 sobre TR-002, del técnico, vuelve a la autorización (127 → 129) y, autorizada, se inicia sin otra evaluación.
  4. **Descarte técnico:** sin motivo es rechazado. Con motivo cancela con DESCARTE_TECNICO, la Orden sigue abierta (307) y luego se devuelve y se cancela.
  5. **Desistimiento total con reparación activa** (DC07C, VAR-REP-043):
     - la solicitud queda en cada trabajo, no se duplica y el técnico ya no puede completar;
     - al interrumpir se cancelan juntos (211 → 305) y la reserva se libera sin consumo;
     - DC31 se cumple: la Orden sigue abierta.
  6. **Antecedentes:** por IMEI con o sin espacios y por serie sin distinguir mayúsculas, sin mezclar otro equipo y sin datos del cliente. Otro rol también consulta.
  7. **Reporte:** cuenta las 7 Órdenes, 2 canceladas, 2 trabajos completados de TECH-001 y 1 unidad consumida, con los pendientes correctos y sin datos personales.
  8. **Administración:**
     - Recepción, Técnico y Coordinación reciben 403 en la administración, al editar Tipos y al configurar Mesas;
     - se rechazan la edición sin cambios, el alta con TR-OTROS o con TR-001 (sin crear nada) y un Tipo inexistente en la Mesa;
     - el cambio de precio de TR-002 (120 000 → 125 000) y el de EST-001 quedan auditados;
     - lo ya registrado conserva su precio (BR-REP-015);
     - precio y Mesa devueltos a sus valores, con el catálogo igual al inicial.

  No se crearon Tipos de Reparación: `tipo_reparacion` no admite borrado y el alta quedaría para siempre.
- **Datos creados, identificados en la base:**
  - 7 Órdenes (OR-000001 a OR-000007), creadas de 17:03:20 a 17:03:42 UTC, con 7 clientes «Cliente Ficticio E2E V14» y sus equipos;
  - 4 evaluaciones, 6 comprobantes, 0 fotos y 0 pagos;
  - movimientos de reserva, consumo y liberación de la prueba;
  - 4 cambios de configuración de ADMIN-001.

  No había eventos fuera de esas Órdenes ni otra actividad.
- **Limpieza** (`supabase/scripts/reinicio_uat/`, actualizado para `evaluacion_tecnica` y `cambio_configuracion`):
  - ensayo correcto y revertido;
  - respaldo previo `uat/20261112T170628Z` (`rt-rma-respaldo-db-gxrv5`);
  - aplicada a las 17:06:57 UTC sobre esas 7 Órdenes.
- **Después:**
  - 0 Órdenes, 0 clientes y 0 evaluaciones y cambios de configuración;
  - BAT-IP14 10/0 conciliado; próxima Orden OR-000001;
  - catálogos, secuencias y conteos iguales al estado inicial;
  - integridad sin problemas (en la limpieza y en el ensayo de restauración en la nube `rt-rma-respaldo-db-r92bz`, con 23 migraciones y 47 tablas);
  - respaldo `uat/20261112T170800Z` (`x8qt8`).
- **Auth:** las 4 cuentas siguen, creadas antes del 12/11, activas, con su identidad sin cambios y vinculadas. Solo cambió `updated_at`, igual al último inicio de sesión.
- **Esquema temporal `rma_respaldo_reinicio`: eliminado** (12/11/2026, 17:19 UTC, `04_eliminar_respaldo.sql` con autorización).
  - Antes de borrarlo se comprobó que tenía solo las 34 tablas de la limpieza de las 17:07 UTC, con las 7 Órdenes y los 7 clientes ficticios, sin eventos ajenos.
  - Lo único que dependía de él fuera del esquema eran sus tablas TOAST: ninguna vista, regla ni clave foránea.
  - La copia cifrada `uat/20261112T170800Z` está íntegra (`SHA256SUMS` correcto, volcados cifrados con `age`) y su manifiesto muestra el estado limpio.
  - Después: 0 Órdenes, BAT-IP14 10/0 conciliado, catálogos y Mesas iguales al estado inicial, 23 migraciones, y las 4 cuentas previas con sus identidades sin cambios y vinculadas.
  - Cloud Run (`00029-kay` al 100 %) y Vercel (`dpl_CRXZ…`, sin conexión a Git) sin cambios. Respaldo diario activo.
  - El próximo reinicio ya puede correr.

### Despliegue de la macroiteración V1.4 en UAT (12/11/2026)

- **Antes:** `mvp-v2` limpio y sincronizado en `5c6137e`; `business/` igual a `420feb9`; tráfico 100 % en `00027-sas`; Vercel `dpl_CdRi5ttv…`, desconectado de GitHub; São Paulo con 21 migraciones, 0 Órdenes y los mismos conteos que el respaldo de las 06:00 UTC, sin actividad; respaldo previo `uat/20261112T145502Z` (ejecución `rt-rma-respaldo-db-5ncpg`).
- **Compatibilidad:** las dos migraciones son aditivas (columna que admite vacío, CHECK ampliado que conserva los valores anteriores, dos tablas inmutables, una vista, permisos y equivalencias con `on conflict do nothing`). Las pruebas de `14108ef` (el código de `00027-sas`) pasan sobre el esquema migrado, salvo las 2 que cuentan tablas. Nueva prueba [`test_permisos_macro_v14.py`](../app/backend/tests/postgres/test_permisos_macro_v14.py): las pruebas PostgreSQL de la evaluación, los adicionales y la configuración corren con un rol de login miembro de `rma_backend`, como `rma_api` en UAT (antes solo corrían como superusuario): 9 de 9; suite `tests/postgres` completa 410 de 410.
- **Migraciones:** `supabase db push --dry-run` mostró solo `20261112000100` y `20261112000200`; aplicadas a las 14:59 UTC. Registradas (23); `detalle.origen_diagnostico` que admite vacío y su CHECK; `cancelacion_origen` con DESCARTE_TECNICO; `evaluacion_tecnica` y `cambio_configuracion` con sus restricciones y triggers de inmutabilidad; vista `historial_precio`; 47 tablas; equivalencias 182, 183, 184 y 128 (94 en total). `rma_backend`: SELECT e INSERT en las tablas nuevas (sin UPDATE ni DELETE), SELECT en la vista y DELETE en `mesa_tipo_reparacion`. `rma_respaldo` lee las tablas nuevas y no escribe. `anon` y `authenticated` sin acceso. Integridad: el ensayo de restauración en la nube (`rt-rma-respaldo-db-8k7zh`) restauró con 23 migraciones, 47 tablas con sus conteos, `verificar_integridad()` sin problemas, secuencias iguales y 4 cuentas.
- **Backend:** revisión `rt-rma-uat-api-00029-kay` (etiqueta `v14-5c6137e`, imagen `sha256:e2568619d764…`), construida desde una exportación limpia de `5c6137e`, con la plantilla de `00027-sas`: las mismas 14 variables (São Paulo, secreto `rma-uat-sp-database-url:1`, CORS solo del frontend, fotos en GCS), la misma cuenta, recursos y escalado. Por la etiqueta: arranque con la base, `/health` 200, 401 sin token y con token inválido, también en los endpoints nuevos (reportes, antecedentes, administración, evaluación y adicionales), `/docs`, `/redoc` y `/openapi.json` 404 y CORS sin origen ajeno.
- **Frontend:** `vercel deploy --prod --skip-domain` desde una exportación limpia de `5c6137e` (`dpl_CRXZubTCVE1ALhZmLe2wHhoZhbWR`, `rt-rma-62sdml5sb…`). El bundle apunta a São Paulo y a la API pública, sin Oregón ni URL de etiqueta, solo con la clave publicable, sin JWT ni claves secretas, y con el contrato nuevo. Las mismas 5 variables `VITE_*`.
- **Corte coordinado:** de 15:13:46 a 15:14:43 UTC (tráfico del backend y `vercel promote`).
- **Después:** tráfico 100 % en `00029-kay`; el dominio sirve `dpl_CRXZ…`; la API pública (las dos URL) repite los controles; la pantalla de ingreso carga sin errores, salvo el `favicon.ico` 404 que ya existía; sin errores, 5xx ni credenciales en los registros. Respaldo posterior `uat/20261112T151635Z` (`rt-rma-respaldo-db-t2lzw`): 23 migraciones; el único cambio de conteos son las 4 equivalencias nuevas.
- **Validación autenticada y E2E:** hecha después, el mismo día (ver arriba).

### Macroiteración de desarrollo funcional (12/11/2026), rama `feat/macro-v14`

Commits sobre `mvp-v2` (`6e6bf0b`), publicados e integrados por avance rápido en `mvp-v2` (`5c6137e`) con el CI en verde. Especificación: `rt-rma-app` `spec/macro-v14` (`420feb9`), sincronizada en `business/`. Diferencias con la baseline: [`discrepancias-baseline-v1.4.md`](../traceability/discrepancias-baseline-v1.4.md), sección H. Sin decisiones nuevas: lo bloqueado por decisiones abiertas figura en la sección I del README de consolidación de `rt-rma-app`.

- **Evaluación técnica (BR-REP-035/036, HP-REP-001/002, VAR-REP-019):** todo Detalle diagnosticado por Recepción se evalúa antes de su primera Ejecución (182 → 183 → 184): CONFIRMADO, DESCARTADO (cancelación por descarte técnico) o REQUIERE_REDEFINICION (127 en el mismo acto). La hace el técnico titular de la toma; no reserva ni consume. Los Detalles anteriores (sin origen del diagnóstico) no la exigen: plan de transición sin migrar datos.
- **Reparaciones adicionales (PROC-REP-128, BR-REP-037):** desde la evaluación (antes del resolver, para que un descarte no deje la Orden sin trabajos) o como acción complementaria durante la participación. Nacen pendientes del cliente en CLIENTE_EXTERNO; la Ejecución en curso sigue.
- **Desistimiento total guiado (DC07C, VAR-REP-043):** con una Ejecución activa se registra la solicitud en cada trabajo; al interrumpir, el técnico los cancela juntos (211 → 305). Lo COMPLETO se conserva; DC31 sin cambios.
- **Antecedentes del equipo (BR-REP-022):** otras Órdenes con el mismo IMEI o número de serie, en el detalle de la Orden.
- **Reporte operativo v1 (DC29, sin umbrales):** pantalla «Reportes».
- **Configuración (DC23, DC23AUD):** pantalla «Configuración», solo Administración y sobre PostgreSQL: Tipos de Reparación y Tipos habilitados por Mesa, con auditoría inmutable e historial de precios. En el modo JSON es de solo lectura.
- **Interfaz:** botones por trabajo con el nombre del trabajo cuando hay varios. Recorridos verificados en el navegador sobre datos locales: evaluación con adicional, inicio, adicional durante la ejecución, antecedentes, reportes y configuración.
- **Migraciones aditivas:** `20261112000100_evaluacion_tecnica.sql` y `20261112000200_configuracion_auditada.sql`, aplicadas en São Paulo el 12/11/2026 (ver el despliegue).
- **Pruebas:** JSON 1777 pasan, 0 fallan (397 omitidas, las de PostgreSQL); `tests/postgres`: suite completa 400 pasan y 1 falla (la prueba que cuenta tablas y vistas: 47 y 7 por la adición prevista; ajustada, su archivo pasa 18 de 18); compatibilidad hacia atrás: las de `14108ef` sobre el esquema migrado, 387 pasan y 2 fallan, ambas pruebas de inventario del esquema; `ruff` sin errores; frontend: typecheck, 124 tests y build; `npm run validate:all` y `validate:v1.4` en verde; búsqueda de secretos limpia.
- **Cierre de QA (12/11/2026):** la transición no deja omitir la evaluación (toda alta nueva fija el origen, el cliente no puede elegirlo y RT_INTERNO también la exige); Configuración probada en el navegador contra PostgreSQL local (alta, edición, Mesas, auditoría y persistencia tras recargar); reportes, antecedentes y administración exigen sesión, la administración da 403 a los demás roles y las consultas no devuelven datos personales del cliente; rendimiento del reporte medido y con umbral de reemplazo ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P1-12); trazabilidad en [`traceability/macro-v14.yaml`](../traceability/macro-v14.yaml); README del backend al día con PostgreSQL.
- **Regresión final del cierre:** JSON 1783 pasan, 0 fallan (397 omitidas, las de PostgreSQL); `tests/postgres` 401 pasan, 0 fallan; `ruff`, typecheck, 124 tests y build del frontend; `validate:all`, copia de `business/` contra `420feb9`, búsqueda de secretos y `git diff --check` en verde.

### Despliegue de la iteración 1 en UAT (12/11/2026)

- **Antes:** Git limpio en `14108ef`; tráfico 100 % en `00024-top`; Vercel `dpl_6vsL…`, desconectado de GitHub; São Paulo con 0 Órdenes, 20 migraciones y sin columnas nuevas; respaldo previo `uat/20261112T031447Z` (ejecución `rt-rma-respaldo-db-jsk68`); `business/` igual a `708d81b`.
- **Compatibilidad hacia atrás demostrada:** las pruebas `tests/postgres` de `d226fd2` (el código de `00024-top`) sobre sus 20 migraciones más la nueva: 383 de 384 pasan. La única falla es la prueba SQL que cuenta exactamente 51 tipos de evento (ahora 52 por EV-REP-052): es la adición prevista, no un fallo de funcionamiento.
- **Migración:** `supabase db push --dry-run` mostró solo `20261111000100`; aplicada. Registrada, 13 columnas y 3 restricciones nuevas, 52 eventos de negocio, 90 equivalencias, permisos de `rma_backend` y `rma_respaldo` sobre las columnas nuevas y `verificar_integridad()` sin problemas.
- **Backend:** revisión `rt-rma-uat-api-00027-sas` (etiqueta `it1-14108ef`, imagen `sha256:a3d960a7aa5d…`), con la plantilla de `00024-top` (São Paulo, secreto `rma-uat-sp-database-url:1`, CORS solo del frontend, fotos en GCS). Por la etiqueta: arranque con la base (sin base no arranca), `/health` 200, 401 sin token y con token inválido, `/docs`, `/redoc` y `/openapi.json` 404, CORS sin origen ajeno.
- **Frontend:** `vercel deploy --prod --skip-domain` desde una exportación limpia de `14108ef`; luego `vercel promote`. Corte coordinado de 03:27:12 a 03:27:24 UTC (tráfico del backend y promoción).
- **Después:** tráfico 100 % en `00027-sas`; Vercel sirve `dpl_CdRi5ttvBwRnxfADjtM4yRVjUkS2`; el bundle apunta a São Paulo y a la API pública, solo con la clave publicable, sin JWT ni claves secretas, con el contrato nuevo; la API pública repite los controles; Auth con registro deshabilitado, solo `email` y JWKS `ES256`; sin errores, 5xx ni credenciales en los registros.
- **Respaldos:** la migración 21 se agregó a `_herramientas/migraciones/` y el ensayo en la nube (`rt-rma-respaldo-db-kk6k6`) restauró con 21 migraciones, 45 tablas, integridad y secuencias correctas y 4 cuentas.
- **Sin validar en UAT:** las lecturas y los recorridos autenticados. Piden la contraseña de una cuenta real (no se usa ni se crea ninguna sin la persona responsable) y los recorridos escriben datos. La cobertura funcional está en las pruebas JSON y PostgreSQL y en la verificación por interfaz sobre datos locales.

### Iteración funcional 1: alineación con V1.4 (11/11/2026), rama `feat/iteracion-1-alineacion-v14`

Commit local sobre `mvp-v2`, sin push ni merge. Diferencias con la baseline: [`discrepancias-baseline-v1.4.md`](../traceability/discrepancias-baseline-v1.4.md), sección G. Trazabilidad: [`iteracion-1-v14.yaml`](../traceability/iteracion-1-v14.yaml).

- **DC15B (`VAR-REP-038`/`039`):** la garantía RMA valida la vigencia de cada Detalle origen (PROC-REP-036: entrega + días de garantía). Vigente: 035 → 036 → 040. Vencida sin excepción: 409 `GARANTIA_VENCIDA`, no se crea la Orden. Con motivo y un usuario autorizado se admite y queda auditado quién, cuándo, por qué, el Detalle y el vencimiento (EV-REP-052). La Orden entregada muestra la vigencia de cada trabajo.
- **DC06:** definir luego de la revisión (075), cerrar esa carga y redefinir (127) son del Técnico; la decisión y el desistimiento del cliente siguen en Recepción.
- **DC07/DC07B (`VAR-REP-042`):** desistir de un trabajo en ejecución registra la solicitud (EV-REP-046) sin cancelar; el técnico solo puede interrumpirlo, indicando cómo queda el trabajo y si se puede revertir; al interrumpir se cancela, con la solicitud conservada. DC31 sin cambios.
- **DC11 (`VAR-REP-041`):** cortesía total como Ajuste Comercial de clase CORTESIA: conserva los pagos, deja saldo a favor y bloquea la entrega hasta la devolución.
- **Interfaz:** los cuatro recorridos y DC06 se completaron en el navegador sobre datos locales (formulario de garantía con vigencia y excepción, cortesía, solicitud de desistimiento, interrupción con estado y reversibilidad).
- **Migración aditiva** `20261111000100_it1_alineacion_v14.sql`: columnas que admiten vacío, `descuento.clase` con valor por defecto, EV-REP-052 y tres equivalencias del historial. No se aplicó en ninguna base remota.
- **Pruebas:** JSON 1717 pasan y 29 se saltean; `tests/postgres` 387 pasan; `ruff` sin errores; frontend: typecheck, 123 tests y build; `npm run validate:all` en verde.
- **Pruebas** de la primera entrega: JSON 1717, `tests/postgres` 387 y frontend 123.

**Cierre funcional (11/11/2026): decisiones DEC-IT1-01 a 05.** Especificadas en `rt-rma-app` (`708d81b`, rama `spec/iteracion-1-decisiones`: reglas, PROC-REP-036, VAR-REP-038/039/041/042, Features, registro con ABI-04, 18, 26 y 33 cerrados, matriz, diseño lógico y vistas) y sincronizadas en `business/`.

- **DEC-IT1-01:** la excepción de garantía la autorizan Recepción, Coordinación RMA o Administración; el Técnico no. Lo valida el backend.
- **DEC-IT1-03:** vigencia y excepción **por trabajo**. Un pedido con un vencido sin excepción no crea nada e informa los elegibles; la pantalla pide un motivo por cada vencido o permite desmarcarlos. La excepción vive en cada fila de `orden_detalle_origen` (la migración `20261111000100` se ajustó en el lugar: no estaba publicada ni aplicada).
- **DEC-IT1-02:** cortesía total o parcial (porcentaje o importe) con el mismo Ajuste Comercial; la otorgan, modifican o quitan los tres roles. Con saldo a favor la entrega se bloquea hasta devolver. El ajuste es idempotente (`Idempotency-Key`, efectivo con PostgreSQL).
- **DEC-IT1-04 y 05:** reversibilidad Sí o No y descripción obligatoria al interrumpir para cancelar; la cancelación efectiva queda a nombre del técnico que interrumpió, separada de la solicitud de Recepción.
- **Interfaz:** recorridos verificados en el navegador con los roles de cada decisión (excepción de un trabajo entre tres, desmarcar vencidos, cortesía parcial con devolución y entrega, modificar o quitar, desistimiento e interrupción no reversible).
- **Pruebas finales:** sección F.

### Preparación para el cambio de computadora (11/11/2026)

- [`CONTINUIDAD.md`](CONTINUIDAD.md) reescrito con la arquitectura de São Paulo; es la guía para retomar.
- Auditoría de portabilidad: [`AUDITORIA_PORTABILIDAD.md`](AUDITORIA_PORTABILIDAD.md).
- La guía de pruebas manual del UAT quedó versionada en [`qa/guia-pruebas-uat.html`](qa/guia-pruebas-uat.html).
- El commit local de `rt-rma-app` se archivó en `archivo/test-v1.2-3cf273e`.
- Se traslada a mano la clave privada `age` ([`CONTINUIDAD.md`](CONTINUIDAD.md), sección 7).

### Consolidación técnica cerrada (11/11/2026)

- **Respaldo operativo:** la persona responsable descifró la copia real (`uat/20261111T193144Z`) con su clave privada: `rma.dump.age` y `auth.dump.age` dan `PGDMP`.
- **Infraestructura de São Paulo** (verificación de solo lectura):
  - `00024-top` con el 100 % del tráfico;
  - Vercel `dpl_6vsL…` publicado contra São Paulo;
  - Job y Scheduler de respaldo habilitados, con 4 copias en el bucket;
  - sin errores recientes.
- **Git:** todo publicado; `feat/postgresql-esquema` y `mvp-v2` en el mismo commit.
- **Siguiente etapa:** desarrollo funcional.

### Respaldo diario activo y limpieza posterior al corte (11/11/2026)

- **Inicio de sesión manual verificado** en los registros: lecturas autenticadas con 200 después del corte.
- **Limpieza:** se quitaron las etiquetas `saopaulo` y `corte` y se borró la vista previa `rt-rma-k1qeeu33d`. Sin cambios de tráfico; `00020-tux` (`auth`) y `dpl_F1M6…` se conservan.
- **Respaldo:** activo, con el Job `rt-rma-respaldo-db`, el Scheduler `rt-rma-respaldo-diario` (03:00 de Argentina) y el bucket `rt-rma-uat-respaldos`, inmutable 30 días.
  - Usa el rol de solo lectura `rma_respaldo`, no el administrador.
  - Primera copia `uat/20261111T193144Z` verificada; ensayo de restauración completo en la nube.
  - Descifrado con la clave real: OK (ver «Consolidación técnica cerrada»).

### Cierre técnico posterior al corte (11/11/2026)

- **Git:** `5ebf474` publicado; `feat/postgresql-esquema` y `mvp-v2` en el mismo commit, por avance rápido. `seguridad` en verde y ningún despliegue de Vercel.
- **Respaldos:** compatibles con São Paulo; costo estimado menor a US$ 0,15 por mes. Falta la autorización para crear los recursos ([`RESPALDOS.md`](RESPALDOS.md)).
- **Limpieza:** no se hizo, porque todavía no hay un inicio de sesión real después del corte.
- **Deuda técnica** consolidada en [`DEUDA_TECNICA.md`](DEUDA_TECNICA.md).

### Corte del UAT a São Paulo (11/11/2026)

- **Publicado:** `d226fd2` en Cloud Run (`00024-top`, 100 %) y en Vercel (`dpl_6vsL…`), sobre Supabase São Paulo. Incluye DC31 corregido y `/docs`, `/redoc` y `/openapi.json` cerrados.
- **Antes:** São Paulo volvió a cero Órdenes, porque `OR-000001` tenía datos personales reales. Ensayo con huella idéntica; copia externa protegida, que se borra el 25/11/2026.
- **Verificado:** 401 sin token en todas las rutas, documentación cerrada, CORS solo para producción, bundle sin Oregón ni claves secretas, `verificar` 9/9 y registros sin errores.
- **Pendiente:** el inicio de sesión manual de las 4 personas usuarias.
- **Detalle:** [`MIGRACION_SUPABASE_SAO_PAULO.md`](MIGRACION_SUPABASE_SAO_PAULO.md), sección 16.

### Integración separada del despliegue (11/11/2026)

- **Vercel:** `rt-rma-uat` está desconectado del repositorio. Antes, cada push creaba un despliegue y un push a `mvp-v2` publicaba en producción. Sin cambios en variables, dominios ni el despliegue activo (`rt-rma-n49rz9qgv…`). Desactivar `createDeployments` no alcanzó ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), al principio).
- **`mvp-v2`:** integrada por avance rápido, sin force push; P0-2 queda pendiente solo para `main`.
- **DC31:** `ac619ed` corrige la devolución previa a cancelar en Órdenes con resultado (P0-4).

### Consolidación técnica (11/11/2026): commits locales, sin push

- **Estado real verificado:** el público sigue en Oregón (`00020-tux`, `rt-rma-n49rz9qgv…`), coherente. El corte no se ejecutó. São Paulo tiene una Orden de la prueba manual de la vista previa.
- **Commits:** reinicio, herramientas de migración, documentación, cierre de `/docs` (`4af9854`), respaldo cifrado probado de punta a punta (`bea870a`), CI y documentos de cierre.
- **Documentos nuevos:**
  - [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md): despliegue, CI y vuelta atrás;
  - [`RESPALDOS.md`](RESPALDOS.md);
  - [`CHECKLIST_SEGURIDAD_DESPLIEGUE.md`](CHECKLIST_SEGURIDAD_DESPLIEGUE.md);
  - [`DEUDA_TECNICA.md`](DEUDA_TECNICA.md).

Resumen: [`CIERRE_CONSOLIDACION_TECNICA.md`](CIERRE_CONSOLIDACION_TECNICA.md).

### Supabase en São Paulo, listo para el corte (11/11/2026): commits `0724fca` y `1c06be5`

**Proyecto nuevo:** `db-rt-rma` (`pcdnmhzwhzymznojndrn`, `sa-east-1`, plan Free).

- **Esquema:** las 20 migraciones del repositorio.
- **Datos:** maestros, usuarios y stock inicial copiados por código.
- **Cuentas de Auth:** las 4, con el mismo id y la misma contraseña (hash bcrypt, por la API de administración).
- **Conexión:** `rma_api` igual al de Oregón, secreto nuevo `rma-uat-sp-database-url:1` y TLS `verify-full` con la CA de la imagen.

**Validación:**

- `verificar` 9/9 y `comparar` 32/32 contra Oregón.
- Recorridos funcionales (HP-REP-001, DC31, idempotencia, stock y permisos): TODO OK; las Órdenes de prueba se borraron con el reinicio.

**Rendimiento:**

- viaje a la base: 179 → 3 ms;
- lecturas en el servidor: 1,08 → 0,06 s; en el cliente, −82,7 %;
- comandos: 2,4–4,7 → 0,24–0,50 s.

**Revisión de corte:** `rt-rma-uat-api-00023-zus` (etiqueta `corte`), sin tráfico. El UAT público sigue en Oregón (`00020-tux`).

Plan, resultados, corte y vuelta atrás: [`MIGRACION_SUPABASE_SAO_PAULO.md`](MIGRACION_SUPABASE_SAO_PAULO.md).

### Despliegue de autenticación y DC31, y reinicio de datos de UAT (10/11/2026)

- **Despliegue:** `61e2a14` en `rt-rma-uat-api-00020-tux` (100 %) y en Vercel (`rt-rma-n49rz9qgv…`). Supabase Auth de Oregón tiene 4 cuentas vinculadas a `ADMIN-001`, `COORD-001`, `RECEP-001` y `TECH-001`. Se aplicó la migración `20261110000100_dc31_cancelacion.sql`.
- **Reinicio de datos:** con [`supabase/scripts/reinicio_uat/`](../supabase/scripts/reinicio_uat/) se eliminaron las 10 Órdenes ficticias y sus datos (402 filas) y las 42 fotos del bucket. El UAT quedó en cero Órdenes, con BAT-IP14 10/0. El respaldo externo queda fuera del repositorio.

### Circuito de cancelación DC31 (10/11/2026): desplegado el 10/11

Cancelar un trabajo nunca cancela la Orden: con todos los trabajos cancelados la Orden sigue abierta en `SIN_TRABAJOS_VIGENTES` (PROC-REP-307), sin trabajo técnico. Cancelar la Orden es una acción explícita y terminal (PROC-REP-308, o 306 sin Detalles): exige sin Ejecución, toma, reservas ni saldo, la custodia resuelta, el equipo devuelto si ingresó y ningún trabajo COMPLETO; si algo falla no cambia nada, y si no, cancela lo pendiente y cierra la Orden en el mismo acto. Rechazar o desistir de todo cancela los trabajos (305), no la Orden. La devolución física se registra antes de cancelar. Las Órdenes CANCELADA y abiertas del circuito anterior (OR-000003, 006 y 009 en UAT) lo terminan sin migrar datos: no figuran en Inicio ni Taller, se encuentran en Órdenes. Una Orden sin trabajos vigentes no admite trabajos nuevos: se crea otra Orden. Fuente: `rt-rma-app` `ab928b6` (rama `dc31/cancelacion-explicita`), sincronizada en `business/` ([`sincronizacion-funcional.md`](sincronizacion-funcional.md)). **Antes de desplegarlo** hay que aplicar en Supabase la migración nueva `supabase/migrations/20261110000100_dc31_cancelacion.sql` (aditiva, solo equivalencias del historial para los pasos 305/307/308): sin ella PostgreSQL rechaza guardar esos pasos.

### Autenticación real (09/11/2026): `feat(auth)`, desplegada el 10/11

Supabase Auth (usuario y contraseña, sin registro público) y autorización en FastAPI con los roles de PostgreSQL: token ES256 verificado localmente por JWKS, identidad por `rma.usuario.auth_user_id`, `usuario_id` del pedido igual al de la sesión, 403 por rol en las rutas administrativas y `GET /api/me`. Frontend con `@supabase/auth-js` solo para la sesión. La persona (activo y rol) se lee de PostgreSQL en cada pedido: una desactivación vale desde el pedido siguiente. Sin cambios de reglas de negocio ni de esquema. **No desplegada:** Supabase Auth, Cloud Run y Vercel siguen sin cambios. Diseño, endpoints, configuración y despliegue en [`autenticacion.md`](autenticacion.md). **Ajuste (10/11/2026, sin commit):** los empleados inician sesión con **usuario y contraseña**, sin correo: cada cuenta de Supabase Auth tiene una identidad interna `<usuario>@usuarios.rma.invalid` (dominio reservado), las cuentas las crea, restablece y bloquea Administración con `supabase/scripts/cuentas_rma.py`, y los errores no revelan qué cuentas existen ([`autenticacion.md`](autenticacion.md), sección 3).

### Optimización de rendimiento en UAT (06/11/2026): `c21f289`, `750756c`

Backend en `rt-rma-uat-api-00017-wer` (commit `3249a0a`) y frontend publicado en `rt-rma-uat.vercel.app`. Las lecturas bajaron de 4,5 a 13,6 s a unos 1,0 a 1,2 s, y los comandos de 3,9 a 15,6 s a 2,4 a 4,7 s. Mediciones y riesgos en [`postgresql/integracion-pendientes.md`](postgresql/integracion-pendientes.md).

### Rediseño del frontend (06/11/2026): `fe655d7`

Layout común con sidebar colapsable y barra superior contextual: las acciones que el usuario puede ejecutar quedan en la barra (las excepcionales en «Más acciones») y cada una abre su formulario en una ventana que conserva lo escrito. Alta de Orden, inventario y fotos también en ventanas. «Pendientes» reemplaza el «Próximo paso» con las tareas y avisos de `orden.situacion`. Sin cambios de reglas, permisos, endpoints ni idempotencia. 95 tests del frontend y TypeScript sin errores; recorrido funcional local verificado.

### E8, preparación (06/11/2026): `2444773`

`RMA_DB_REMOTO_HABILITADO` habilita una URL remota (solo con `verify-full`); permisos de `rma_backend` verificados localmente; inspección de solo lectura de DEV/UAT con `rma_api`. Procedimiento en [`postgresql/e8-activacion-supabase.md`](postgresql/e8-activacion-supabase.md) y resultados en [`CHECKPOINT_PRE_DEPLOY.md`](CHECKPOINT_PRE_DEPLOY.md), sección 3. Ninguna migración remota aplicada.

### Base del esquema (02/11/2026): `28b9d15` y `44e8da3`

- Diseño lógico y físico (`docs/postgresql/`) y migraciones, seeds y pruebas SQL en `supabase/`.
- Script que genera la credencial de `rma_api` y la guarda en GCP Secret Manager, sin mostrarla. Otro script verifica TLS a través de Supavisor.
- La CA pública de Supabase, en `supabase/certs/`.

### E0. Preparación de PostgreSQL (03/11/2026): `e325e86`

- `RMA_PERSISTENCIA`: `json` es el valor por defecto; `postgres` valida la configuración y detiene el arranque porque todavía no hay repositories.
- Conexión con psycopg 3, sin sentencias preparadas del lado del servidor. Es una dependencia opcional (`[postgres]`).
- TLS `verify-full` obligatorio contra servidores remotos, con la CA empaquetada en `app/backend/app/datos/supabase-ca.crt` (copia exacta de `supabase/certs`). La URL se valida: no se aceptan varios servidores ni `host`, `hostaddr` o `service` en la query.
- Traducción de SQLSTATE a `ConflictoDeEscrituraError` o `PersistenciaError`, sin exponer secretos ni datos de filas.
- Pruebas contra un PostgreSQL local y descartable (`RMA_TEST_DATABASE_URL`). Cada corrida crea una base con las migraciones de `supabase/` y la borra al terminar.

### E1. Unidad de trabajo (04/11/2026): `6b5cdb8`

- **Contrato `UnidadDeTrabajo`** en `app/backend/app/repositories/unidad_de_trabajo.py`. Los 14 usos de `seccion_critica_*` pasan a `contexto.transaccion()`.
- **Implementación JSON** (`UnidadDeTrabajoJson`): el mismo lock de proceso y el mismo alcance que antes. Da exclusión mutua, no atomicidad.
- **Implementación PostgreSQL** (`app/backend/app/storage/postgres/transaccion.py`), probada solo contra la base local y todavía no conectada a la aplicación:
  - **Pool:** psycopg-pool configurable; si se agota, responde 503 `PERSISTENCIA_NO_DISPONIBLE`.
  - **Inicio:** `BEGIN` con `SET LOCAL lock_timeout` (5 s) y `statement_timeout` (15 s).
  - **Fin:** `COMMIT`, o `ROLLBACK` ante cualquier excepción.
  - **Anidadas:** se unen a la exterior, sin savepoints. Una falla anidada que se atrapa invalida la transacción: no se confirma nada.
  - **Errores:** sin reintentos automáticos; el 409 conserva `sqlstate` y `reintentable`.
- **Revisiones y correcciones:**
  - **H1:** una transacción es del hilo y la tarea asyncio que la abrieron; un contexto copiado no la usa.
  - **M1:** un `COMMIT` o `ROLLBACK` enviado fuera de la unidad se detecta, y el diagnóstico no afirma una reversión que no ocurrió.
  - **QA-1:** un contexto heredado de una transacción que ya terminó puede abrir la suya.
  - **Veredicto de la QA independiente:** APPROVED WITH OBSERVATIONS.
- **Pruebas** (04/11/2026, PostgreSQL 17 local):
  - suite JSON completa: 1371 passed, 49 skipped (las de PostgreSQL, sin la base local);
  - conjunto PostgreSQL más concurrencia JSON: 120 passed en tres corridas, incluido un uvicorn real con pedidos concurrentes;
  - `ruff check` sin errores.
- **Diferencias con el plan original:**
  - E1 incluyó la unidad PostgreSQL, que estaba prevista solo en JSON;
  - la atomicidad de los procesos 210 y 211 (stock y Orden) pasó a E5.

### E2. Consultas dedicadas (05/11/2026)

El detalle, con el inventario de accesos, los contratos y las pruebas, está en [`postgresql/e2-consultas-dedicadas.md`](postgresql/e2-consultas-dedicadas.md).

- **Siete contratos nuevos** en `OrdenReparacionRepository`, implementados en JSON:
  - `obtener_para_modificar` y `reservar_codigo`, que exigen la transacción de la unidad de trabajo;
  - `listar_abiertas`, `listar_por_dni_cliente`, `listar_con_reservas` (conjunto candidato), `listar_con_movimientos` y `claves_de_fotos`.
- **Reemplazos:** 13 de los 14 recorridos completos con `listar()`. Quedan dos usos justificados: el listado general (`GET /orders`) y las evidencias de faltante (F-03).
- **Principio:** el repository filtra por datos persistidos; las reglas siguen en los services.
- **QA independiente:** APPROVED WITH OBSERVATIONS.
  - Se corrigieron tres hallazgos: QA-E2-1 (las bandejas y el detalle de un insumo leen dentro de una transacción), QA-E2-2 (`listar_con_reservas` es un conjunto candidato) y QA-E2-3 (`ValueError` ante parámetros inválidos).
  - QA-E2-4 a QA-E2-10 quedaron registrados.
- **Pruebas** (05/11/2026):
  - suite JSON completa: 1430 passed, 49 skipped (las de PostgreSQL, sin la base local);
  - PostgreSQL 17 local más contrato, consistencia, equivalencia y concurrencia: 179 passed en tres corridas;
  - prueba diferencial de 56 pedidos HTTP contra el código anterior a E2: 0 diferencias;
  - `ruff check` sin errores y `npm run validate:all` pasa.
- **Diferencia con el plan:** el contrato agregado `stock_disponible(insumo_ids, bloquear)` pasó a E5 (DE-1).

### E3. Infraestructura SQL y catálogos (05/11/2026)

El detalle (diseño, implementación, QA y correcciones) está en [`postgresql/e3-catalogos-diseno.md`](postgresql/e3-catalogos-diseno.md), secciones 11 a 13. Los pendientes están en [`postgresql/integracion-pendientes.md`](postgresql/integracion-pendientes.md).

- **Infraestructura (E3-A):**
  - un registro de consultas SQL estáticas, con clasificación `LECTURA` o `ESCRITURA`;
  - un lector y un ejecutor restringidos, que validan vigencia y dueño en cada operación (QA-2 y QA-3) y usan siempre el protocolo extendido;
  - `lectura()` con una transacción breve `READ ONLY`;
  - el pool, con un único reemplazo de una conexión cortada (M2), «sin conexión» distinguido de «pool agotado», topes de configuración, `max_idle` y `cerrar_pool`.
- **Catálogos (E3-B):**
  - `PostgresCatalogosRepository` (13 lecturas; el stock queda para E5) y `PostgresModelosEquipoRepository`;
  - pruebas de contrato iguales para JSON y PostgreSQL.
- **Migración local** `20261105000100_e3_catalogos.sql`:
  - `rma.insumo.clave` para el id del dominio, y `orden` en usuarios y medios de pago;
  - una guarda que impide aplicarla sobre datos existentes sin el procedimiento de E8.

  Las cargas iniciales se regeneraron, con validación de referencias y verificación de identidades.
- **M3:** validada contra Supavisor DEV/UAT, solo lectura y con 14 de 14 verificaciones. Su alcance real está en la sección 11.2 del diseño.
- **Auditoría:** una QA independiente, una QA final y una verificación focalizada. Resultado: **APPROVED WITH OBSERVATIONS**, con todos los hallazgos corregidos o registrados con su etapa.
- **Pruebas al cierre** (PostgreSQL 17 local):
  - suite JSON completa: 1639 passed y 121 skipped (las de PostgreSQL, sin la base);
  - conjunto PostgreSQL (E1 a E3, cargas y generador): 460 passed en dos corridas de unos 62 s;
  - pruebas SQL de Supabase: todas pasan;
  - `ruff check` y `ruff format --check` sin errores, y `npm run validate:all` pasa.
- **Sin cambios** en la aplicación, la API, el frontend, Cloud Run, Vercel ni Supabase remoto. PostgreSQL sigue desactivado.

### Bloque A: A0, A1, A2 y A4 (05/11/2026)

El detalle está en [`postgresql/e4-e7-diseno-integrado.md`](postgresql/e4-e7-diseno-integrado.md), secciones 13 y 14, y el resumen para continuar en [`postgresql/CHECKPOINT_A4_HANDOFF.md`](postgresql/CHECKPOINT_A4_HANDOFF.md).

- **A0, A1 y A2:** migración aditiva, `PostgresOrdenReparacionRepository`, alta y lectura sin N+1, bloqueo con `FOR NO KEY UPDATE`, guardado incremental y versión. QA independiente: **APPROVED WITH OBSERVATIONS**.
- **QA-A2-H1 y L-3:** resueltos y aprobados. Una Orden existente solo se guarda si viene de `obtener_para_modificar` en la misma transacción. Una restricción violada ya no se presenta como un conflicto, y el cliente no recibe detalles SQL.
- **A4:** recepción y sus versiones, notas, check-in, fotos, documentos con reemplazos, entrega y devolución. Implementado, probado y aprobado para continuar.
- **Migraciones:** dos nuevas, aditivas, aplicadas y verificadas **solo en PostgreSQL local**.
- **Sin cambios** en el dominio, la API, el frontend, Cloud Run, Vercel ni Supabase remoto. PostgreSQL sigue desactivado.

### Bloque A: A3, finanzas (06/11/2026): `bd59bd3`

Detalle en [`postgresql/e4-e7-diseno-integrado.md`](postgresql/e4-e7-diseno-integrado.md), sección 15.

- Pagos (anticipo, parcial, final), anulación, devoluciones de dinero, descuentos y `pago_id` del historial, con guardado incremental, versión y medios de pago por clave foránea.
- Migración aditiva `20261106000300_e4_finanzas.sql`, aplicada **solo en PostgreSQL local**.
- Pruebas: 20 nuevas de A3 pasan. Validación integrada de `tests/postgres`: 295 pasan y 1 falla por una carrera anterior a A3 (A3-3, MINOR).
- **Sin cambios** en el dominio, la API, el frontend ni Supabase remoto. PostgreSQL sigue desactivado.

### Bloque A: A5, consultas dedicadas (06/11/2026): `bd59bd3`

Detalle en [`postgresql/e4-e7-diseno-integrado.md`](postgresql/e4-e7-diseno-integrado.md), sección 16.

- Las consultas dedicadas de E2 en PostgreSQL, con la semántica de JSON: abiertas, por DNI, con reservas, con movimientos y claves de fotos.
- QA-A2-M2 resuelto sin cambiar el aislamiento: dentro de un comando la carga se valida por versión y cada Orden no bloqueada se ve en una sola versión.
- Bandejas, pendientes de autorización, búsqueda por DNI y comprobante de ingreso dan lo mismo en JSON y en PostgreSQL.
- Pruebas: contrato E2 con las dos implementaciones (46 pasan, 16 se saltean hasta A6), 10 pruebas nuevas, e integración focalizada (148 pasan, 1 falla por A3-3).
- **Sin cambios** en el dominio, la API, el frontend ni Supabase remoto. PostgreSQL sigue desactivado.

### Bloque A: A6, reservas (06/11/2026): `bd59bd3`

Detalle en [`postgresql/e4-e7-diseno-integrado.md`](postgresql/e4-e7-diseno-integrado.md), sección 17.

- Reservas de insumos en el libro de inventario, con el bloqueo de insumos por `clave` después de la Orden (DI-2). Dos técnicos por la última unidad: uno reserva y el otro recibe la reserva fallida funcional.
- QA-A2-M1 y QA-A2-M4 resueltos. Migración `20261106000400_e5_reservas.sql`, solo local.
- Pruebas: 14 nuevas, contrato E2 con reservas (61 pasan, 1 se saltea hasta A7), 121 JSON de la reserva y 28 SQL y de migraciones.
- **Sin cambios** en el dominio, los services, la API, el frontend ni Supabase remoto. PostgreSQL sigue desactivado.

### Bloque A: A7, consumo, ingresos y ajustes (06/11/2026): `bd59bd3`

Detalle en [`postgresql/e4-e7-diseno-integrado.md`](postgresql/e4-e7-diseno-integrado.md), sección 18.

- Consumo y liberación del 210 en el libro; ingresos y ajustes con el motivo libre (DI-8 aprobada); el libro como fuente de verdad, con verificación del saldo que calcula el service (DI-1).
- A6-1 y A6-2 resueltos. Migración `20261106000500_e5_movimientos.sql`, solo local.
- Pruebas: 17 nuevas; contrato E2 completo con las dos implementaciones; corpus con movimientos (171 pasan, falla A3-3).
- **Pendiente de decisión:** A7-1, H-1 en el service antes de activar PostgreSQL.
- **Sin cambios** en el dominio, los services, la API, el frontend ni Supabase remoto. PostgreSQL sigue desactivado.

### Bloque B: B4 a B6, activación local (06/11/2026): `b84b87a`

Detalle en [`postgresql/e4-e7-diseno-integrado.md`](postgresql/e4-e7-diseno-integrado.md), sección 22. `RMA_PERSISTENCIA=postgres` arranca la app real sobre PostgreSQL **local** (sin fallback a JSON; una URL remota se rechaza hasta E8). Recorrido vivo con pagos, inventario e idempotencia, y los datos sobreviven al reinicio. 277 pruebas focalizadas pasan; las suites completas quedan para el despliegue.

### Bloque B: B2 y B3, COMMIT incierto y claves en la pantalla (06/11/2026): `b84b87a`

Detalle en [`postgresql/e4-e7-diseno-integrado.md`](postgresql/e4-e7-diseno-integrado.md), sección 21.

- COMMIT incierto: 503 `PERSISTENCIA_RESULTADO_INCIERTO` sin afirmar nada; con clave, se devuelve lo confirmado. Fotos y catálogo con clave.
- La pantalla manda la clave en las operaciones que crean registros: la misma al reintentar, otra en una operación distinta. El inventario ya no cambia su `operacion_id` en cada clic.
- Validación integrada: 20 PostgreSQL, 140 JSON, 87 del frontend, `tsc` y ruff sin errores.

### Bloque B: B1, idempotencia en el servidor (06/11/2026): `b84b87a`

Detalle en [`postgresql/e4-e7-diseno-integrado.md`](postgresql/e4-e7-diseno-integrado.md), sección 20.

- Encabezado opcional `Idempotency-Key` en los comandos que crean registros: un reintento devuelve la respuesta ya confirmada; dos solicitudes simultáneas con la misma clave ejecutan una vez; la misma clave con otros datos da 422.
- Migración `20261107000100_e6_idempotencia.sql`, solo local. Pruebas: 12 nuevas y 167 JSON de los endpoints afectados.
- **Cambio de API, aditivo:** el encabezado opcional y el 422 (B1-3). Sin clave, nada cambia. PostgreSQL sigue desactivado; JSON ignora la clave.

### Bloque A: A8, cierre e integración (06/11/2026): `bd59bd3`

Detalle en [`postgresql/e4-e7-diseno-integrado.md`](postgresql/e4-e7-diseno-integrado.md), sección 19.

- DI-3 (H-1) implementada en el service, en los dos modos: un ajuste no deja el disponible negativo. Cambiaron dos pruebas JSON, por esa regla aprobada.
- A3-3 resuelto; A5-3 aceptado (409 con rollback); A6-3 verificado sin cambio; L-3 reforzada.
- Los recorridos reales del corpus corren por HTTP sobre PostgreSQL y dan lo mismo que en JSON, con saldos, stock e integridad.
- Validación integral: PostgreSQL 704 pasan, ninguna falla; JSON 1663 pasan y 341 se saltean (las de PostgreSQL, sin la base); ruff sin errores.
- **Sin cambios** en el dominio, la API, el frontend ni Supabase remoto. PostgreSQL sigue desactivado.

## C. Estado de la migración

Plan aprobado el 03/11/2026. Las etapas y sus dependencias son las del plan; los criterios de aceptación se resumen debajo.

| Etapa | Estado | Próxima acción |
|---|---|---|
| E0: Preparación | Completada (`e325e86`) | Ninguna |
| E1: Unidad de trabajo | Completada (`6b5cdb8`) | Ninguna |
| E2: Consultas dedicadas | Completada (`feat(postgres): implementar consultas dedicadas E2`) | Ninguna |
| E3: Infraestructura SQL y catálogos | Completada (`feat(postgres): implementar infraestructura SQL y catalogos E3`) | Ninguna |
| E4: Orden (guardado por agregado) | Completada (`f8ade83`, `bd59bd3`) | Ninguna local; migraciones remotas en E8 |
| E5: Inventario | Completada (`bd59bd3`) | Ninguna local; migraciones remotas en E8 |
| E6: Acciones e idempotencia | Completada (`b84b87a`) | Ninguna local; migración remota en E8 |
| E7: Equivalencia completa | Completada (`b84b87a`) | B4 a B6: cableado, equivalencia de los recorridos y activación local. Las suites completas en los dos modos quedan para preparar el despliegue |
| E8: DEV/UAT | **Completada** (06/11/2026, `17bf69a`) | 19 de 19 migraciones en `rt-rma-db`, `verificar_integridad()` vacío. Cargados los catálogos demo (`seeds/desarrollo`): el entorno es UAT, solo para datos de prueba |
| E9: Cloud Run y Vercel | **Completada** (06/11/2026) | `rt-rma-uat-api` sobre PostgreSQL; frontend en `rt-rma-uat.vercel.app`, publicado por CLI. Hoy `00020-tux`, con autenticación (10/11). `00017-wer` no tiene autenticación: no sirve como vuelta atrás |
| E10: Supabase en São Paulo | **Preparada** (11/11/2026) | `db-rt-rma` migrado y validado; revisión `00023-zus` sin tráfico. Falta el corte coordinado ([`MIGRACION_SUPABASE_SAO_PAULO.md`](MIGRACION_SUPABASE_SAO_PAULO.md), sección 16) |

**Infraestructura:**
- Supabase DEV/UAT (Oregón) tiene las 20 migraciones aplicadas y es la persistencia de UAT; São Paulo tiene las mismas 20, aplicadas desde cero el 11/11. E3 se aplicó en una transacción con `supabase db query --remote` (`supabase/scripts/e8_aplicar_e3.sql`); el trigger `insumo_clave_por_defecto` se conserva.
- La migración de E3 y las dos del Bloque A están aplicadas y verificadas únicamente en PostgreSQL local.
- No hay datos operativos históricos que migrar. Se conservan los catálogos remotos existentes (5 medios de pago y 36 modelos técnicos).
- PostgreSQL es la persistencia del UAT publicado y de la app local (`RMA_PERSISTENCIA=postgres`).

Alcance y criterio de aceptación de cada etapa pendiente:

- **E4.** Mapeador de carga y guardado por agregado, versiones de Detalle, `salida` y documentos, más la implementación PostgreSQL de los contratos de E2 sobre Órdenes. La fixture `HP-REP-001` y unas 10 Órdenes representativas vuelven idénticas después de guardarlas y cargarlas.
- **E5.** Incluye el contrato agregado `stock_disponible(insumo_ids, bloquear)`, diferido desde E2 (DE-1). Dos hilos compiten por la última unidad: uno gana y el otro recibe el error funcional. No hay deadlocks y `verificar_integridad()` no devuelve filas.
- **E6.** Un reintento con la misma clave devuelve el mismo resultado sin duplicar filas, y el rechazo queda registrado.
- **E7.** Respuestas idénticas en los dos modos (sin contar uuid ni horarios), sin ninguna violación de integridad de la base.
- **E8.** Se informan p50 y p95 por comando; con eso se decide la región. No se registra ningún secreto.

## D. Decisiones arquitectónicas vigentes

**Generales:**
- JSON sigue siendo el comportamiento por defecto. `RMA_PERSISTENCIA=postgres` activa PostgreSQL entero, sin modo mixto ni fallback: local por defecto; un servidor remoto solo con `RMA_DB_REMOTO_HABILITADO=true` y `verify-full`.
- La migración no cambia reglas de negocio. Los únicos cambios de comportamiento aprobados son H-1 a H-4 del diseño lógico, y se aplican igual en los dos modos.
- Se preservan los tests existentes y la compatibilidad funcional: una etapa no cambia expectativas sin aprobación.
- Ninguna credencial va en el repositorio, el frontend ni los logs. A PostgreSQL se accede solo desde FastAPI, con TLS `verify-full` contra servidores remotos.

**Tecnología:**
- psycopg 3 síncrono con psycopg-pool, sin ORM.
- `guardar(orden)` por agregado; los services no cambian.
- La numeración de Órdenes admite huecos.
- El Cliente es una entidad compartida, con una copia histórica en la Orden.
- Las pruebas usan un PostgreSQL local descartable.
- La región se decide después de medir la latencia (E8).

**Transacciones:**
- Son explícitas: las abre la capa de aplicación con `contexto.transaccion()`, nunca una dependencia de FastAPI.
- Dentro de una transacción no se llama a servicios externos (fotos, fuente por DNI, catálogo de Ventas).
- Solo la unidad de trabajo envía `BEGIN`, `COMMIT` y `ROLLBACK`. Los repositories nunca controlan la transacción.
- La transacción pertenece al hilo y la tarea que la abrieron:
  - un contexto heredado de otro dueño, con la transacción todavía vigente, no puede usarla ni abrir otra;
  - un contexto heredado de una transacción que ya terminó puede abrir una nueva e independiente.
- No hay reintentos automáticos sin un diseño explícito.

**Consultas (E2):**
- El repository filtra por datos persistidos; las reglas (situación, autorización, reservas pendientes) siguen en los services.
- Toda lista se devuelve por número de Orden ascendente.
- `obtener_para_modificar` y `reservar_codigo` exigen la transacción de la unidad de trabajo, tanto en JSON como en PostgreSQL.
- `listar_con_reservas` devuelve un conjunto candidato: toda Orden con reservas pendientes y ninguna sin `RESERVA`.
- Las respuestas que combinan varias consultas leen dentro de una transacción.

**SQL y catálogos (E3):**
- Los repositories PostgreSQL no reciben la conexión. Piden a la unidad de trabajo un lector (`lectura()`) o un ejecutor (`ejecutor()`).
- Solo se ejecutan consultas registradas con `consulta(nombre, sql, modo=LECTURA | ESCRITURA)`: SQL estático, revisado y parametrizado. El registro no es un analizador de SQL ni una barrera de seguridad completa.
- El lector solo ejecuta consultas `LECTURA`. Fuera de un comando, `lectura()` abre una transacción breve `READ ONLY`.
- El id del dominio del insumo se guarda en `rma.insumo.clave`, distinto del código comercial y del uuid técnico. Usuarios y medios de pago tienen una columna `orden`.
- Los números se devuelven sin ceros de más, y todo listado tiene un `ORDER BY` explícito.
- La migración de E3 no se aplica en un entorno remoto sin la estrategia de identidad aprobada (procedimiento de E8). Su guarda es operativa, no un control de autorización.

**Ajustes obligatorios del plan:**
1. La idempotencia guarda una respuesta estable por operación y detecta una clave reusada con otros parámetros. Mientras el frontend no envíe claves estables (H-4), no protege de verdad.
2. El guardado por agregado detecta cambios y conflictos de forma robusta, no solo por el largo del historial.
3. Se preservan eventos, versiones de Detalle, autorizaciones, tiempos operativos y movimientos de inventario.
4. GCS, la fuente por DNI y la planilla quedan fuera de las transacciones, con compensaciones probadas.
5. Nunca se afirma que el lock JSON da atomicidad entre archivos.
6. No se cambian el login ni el UAT publicado.

**Infraestructura:**
- Cloud Run sigue con una sola instancia mientras el catálogo de Ventas y el limitador por DNI sean locales a cada instancia.
- Cloud Run, Vercel y Supabase remoto no se tocan sin una autorización explícita.

## E. Riesgos y pendientes

El detalle, asignado por etapa, está en [`postgresql/integracion-pendientes.md`](postgresql/integracion-pendientes.md).

| # | Riesgo | Etapa |
|---|---|---|
| E4-MP | Resuelto en A0: los medios de pago predeterminados tienen fila en la base | Cerrado |
| QAF-14 | Resuelto en A0: el registro de consultas rechaza `currval` y `lastval` | Cerrado |
| Riesgos residuales del Bloque A | A5-3 aceptado, DI-3 en la documentación funcional, A4-1, los de datos históricos (E8) y los de E6 y B4 | [`postgresql/e4-e7-diseno-integrado.md`](postgresql/e4-e7-diseno-integrado.md), sección 19.5 |
| DI-8 | Resuelto en A7: el motivo del ajuste es el texto libre y el código del catálogo queda opcional | Cerrado |
| QA-E3-4 | El contador que distingue «sin conexión» de «pool agotado» es por unidad de trabajo: con un pool compartido clasifica mal | Antes de conectar el pool a la aplicación (E7 o E9) |
| QA-E3-8 | La equivalencia de orden y formato numérico con JSON depende de que las fuentes estén ordenadas y normalizadas | E7 o E8 |
| QA-E3-6, QA-E3-7, QAF-5, QAF-12, QAF-13 | Identidad de los insumos y `orden` en DEV/UAT: paso de datos verificado, inventario previo y guarda de la migración | E8 |
| Privilegios | El rol de la aplicación hereda de PUBLIC `TEMP`, `UPDATE` sobre `pg_settings` y funciones de sesión; la defensa hoy es el registro | Política antes de E8 |
| M2 | El reemplazo único de una conexión cortada está resuelto; falta medir los cortes reales desde Cloud Run | E8 |
| QAF-6, QAF-7, QAF-9, QAF-11 | Generador de cargas (listas vacías, validación de valores, `TR-OTROS`) y `orden` de filas nuevas | Antes de cargar catálogos reales, E6 o E8 |
| M4 | Resuelto en B2: 503 `PERSISTENCIA_RESULTADO_INCIERTO` y recuperación con la clave | Cerrado |
| QA-E2-8 | En JSON, las bandejas y el detalle de un insumo retienen el lock global mientras leen (con 1010 Órdenes, 1,2 s y 2,0 s). Riesgo temporal aceptado, con alerta si supera 500 ms de forma sostenida | JSON (hasta PostgreSQL) |
| F-09 | Resuelto: la lectura breve usa `REPEATABLE READ` y, dentro de un comando, la carga se valida por versión (QA-A2-M2, A5) | Cerrado |
| F-05 | La búsqueda por DNI usa la copia de la Orden (A5). Sigue abierto qué hacer con el documento de un cliente reutilizado sin DNI (QA-A2-L1) | B4 |
| F-03, QA-E2-10 | Evidencias de faltante por subcadena de texto; criterio de reserva pendiente con `DESPERDICIO` | E5 |
| L1 a L10 y el resto de E2 y E3 | Observaciones menores de E1, F-07, F-08, QA-E2-4, QA-E2-6, QA-E2-7, QA-E2-9 y QA-E3-L | Por etapa |
| IT1-1 | Resuelto (DEC-IT1-01): la excepción de garantía la autorizan Recepción, Coordinación RMA o Administración | Cerrado |
| IT1-2 | Resuelto (DEC-IT1-02): cortesía total o parcial, por los tres roles. Sigue abierto el permiso del DESCUENTO y su tratamiento bajo lo cobrado (ABI-09, ABI-10) | Cerrado |
| IT1-3 | Resuelto (DEC-IT1-03): vigencia y excepción por trabajo | Cerrado |
| IT1-4 | El intento de garantía rechazado no se registra (ABI-35, pendiente en la baseline) | Posterior |
| IT1-5 | VAR-REP-019 (el técnico redefine antes de ejecutar) no se implementó: depende de la evaluación técnica de BR-REP-035, que el producto no tiene | Posterior |
| IT1-6 | Resuelto (12/11/2026): `20261111000100` aplicada en São Paulo, y también `20261112000100` y `20261112000200` de la macroiteración | Cerrado |
| IT1-7 | Resuelto (12/11/2026): `spec/iteracion-1-decisiones` publicada; la copia funcional se verifica contra `708d81b` | Cerrado |
| IT1-8 | DC07C: desistir de todo con una reparación en curso sigue bloqueado (circuito guiado pendiente) | Posterior |

Otros riesgos registrados:
- **Latencia entre regiones:** resuelta con el corte a São Paulo (11/11/2026). La medición previa está en [`MIGRACION_SUPABASE_SAO_PAULO.md`](MIGRACION_SUPABASE_SAO_PAULO.md), sección 8.
- **Período de vuelta atrás, hasta el 25/11/2026:** Oregón (`00020-tux`, `rt-rma-n49rz9qgv…`, proyecto y secreto) se conserva. En plan Free se pausa a los 7 días sin actividad: hace falta una consulta semanal de solo lectura. Una vuelta atrás pierde lo creado en São Paulo.
- **Respaldo diario de São Paulo activo** desde el 11/11/2026 ([`RESPALDOS.md`](RESPALDOS.md)). Las herramientas del bucket no se pueden reemplazar durante 30 días: se cambian subiéndolas a otra carpeta.
- **Doble escritura no atómica de la Orden al cerrar una reparación** (JSON): ver [`pendientes-producto.md`](pendientes-producto.md).
- **Foto subida cuya registración falla:** ver [`pendientes-producto.md`](pendientes-producto.md). Es una tarea separada, no de una etapa.

## F. Próximos pasos

**Próximo paso (26/11/2026):** retomar la validación manual en local sobre PostgreSQL con `rma_validacion` (ya tiene la migración de las correcciones): el alta sin trabajos VAL-19 a VAL-21 ([`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 16.6), el flujo de ingreso VAL-17 y VAL-18 ([`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 15.5), las correcciones VAL-12 a VAL-16 (sección 14.8), lo que quede de la iteración 3 (sección 13.8, donde W5 a W10 reemplazan V6 y V7) y de la sección 12, y los ajustes que resulten. Después, el QA integral: suite completa del backend, `tests/postgres` completo y E2E (revisar los scripts E2E contra los permisos nuevos). Por último, con autorización explícita para cada acción: push de `feat/ajustes-funcionales-uat`, integración en `mvp-v2` y despliegue en el UAT, con las catorce migraciones pendientes (`20261123000100` a `20261123000300`, `20261124000100` a `20261124001000` y `20261125000100`) y la imagen del backend reconstruida por `openpyxl` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md)).

**Antes (24/11/2026):** la validación manual, por el usuario, de los ocho bloques de ajustes funcionales en local sobre PostgreSQL ([`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), sección 12), y los ajustes que resulten. Después, el QA integral: suite completa del backend, `tests/postgres` completo y E2E. Por último, con autorización explícita para cada acción: push de `feat/ajustes-funcionales-uat`, integración en `mvp-v2` y despliegue en el UAT, con las nueve migraciones pendientes (`20261123000100` a `20261123000300` y `20261124000100` a `20261124000600`) y la imagen del backend reconstruida por `openpyxl` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md)).

**Antes (20/11/2026):** la pasada manual en el navegador de Reparación RT y Configuración v2 con las cuatro cuentas, también a 390 px ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 12, paso 9), y decidir P1-18 (IMEI en los registros) antes de abrir Reparación RT a más personas. Reparación RT etapa 2 necesita autorización aparte.

**Antes (19/11/2026):** autorizar el push de `feat/configuracion-v2` y su integración en `mvp-v2`, y la publicación conjunta de Reparación RT etapa 1 y Configuración v2 en el UAT. Hecho el 20/11/2026 (sección B).

**Antes (19/11/2026):** con la etapa 1 de Reparación RT lista en local, crear la planilla de prueba (B3) y autorizar la integración en `mvp-v2` y el despliegue en el UAT ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 11). **Antes (18/11/2026):** bloque C aprobado en el UAT (C8). Pendientes del bloque C: mover el limitador por DNI a la base antes de permitir más de una instancia (P1-2) y, opcional, que el E2E integral compruebe el control por lote de BAT-IP14 en el escenario 0. **Antes (17/11/2026):** bloque C cerrado en local. **Antes (16/11/2026):** UAT operativo con la iteración de UX de Recepción, escalado a cero desde las 22:54 UTC (sección B). Cada publicación termina quitando su etiqueta temporal y con `verificar_escalado_uat.py` ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 9). Siguen pendientes, con autorización: la pasada manual en un navegador real (P2-17, incluye el diálogo real de impresión y el desborde de «Pendientes» a 390 px), ABI-43 (exportación de Ventas), ABI-42 (para activar DC12) y la integración en `main` (P0-2).

**Antes (12/11/2026):** la macroiteración está desplegada y validada en UAT, con los datos de prueba limpiados (sección B). Queda, opcional, repetir `medir_api.py`: solo mide tiempos y pide la contraseña de `administracion`. Para seguir con lo bloqueado hacen falta las decisiones de la sección I del README de consolidación (garantías ABI-03/34/35/37, comercial ABI-09/10, comunicaciones ABI-13/31, compras ABI-12, equipos ABI-05). DC27A (varios roles) no tiene pendientes y puede ser la próxima iteración.

**Paso anterior:** la iteración 1 está desplegada en UAT (12/11/2026). Falta la validación autenticada con una cuenta real: `probar_entornos.py` y `medir_api.py` (solo lectura, contraseña pedida sin eco) y una pasada manual por los recorridos de la iteración 1 con Órdenes ficticias. Después, la iteración 2. Pruebas del cierre (11/11/2026): JSON 1720 pasan y 29 se saltean; `tests/postgres` 389 pasan; frontend: typecheck, 124 tests y build; `npm run validate:all` en verde; los cinco workflows de CI en verde en la rama y en `mvp-v2`. Quedan además los pendientes operativos con fecha y `main`:

1. **Hecho (11/11/2026):** inicio de sesión manual en `rt-rma-uat.vercel.app`, verificado en los registros.
2. **Hecho (11/11/2026):** limpieza (P2-4) y respaldo diario (P0-1).
3. **Hecho (11/11/2026):** descifrado de una copia real con la clave privada.
   - **El 12/11/2026:** confirmar la primera ejecución programada del respaldo (06:00 UTC).
   - **Cada mes:** el ensayo en la nube.
4. **Hasta el 25/11/2026:** una consulta semanal de solo lectura en Oregón, para que el plan Free no lo pause.
5. **El 25/11/2026:**
   - decidir sobre Oregón: pausarlo o eliminarlo, junto con `00020-tux`, `rma-uat-database-url` y `dpl_F1M6…`;
   - borrar las copias externas con datos personales y la copia descargada `nube-uat-20261111T193144Z` ([`RESPALDOS.md`](RESPALDOS.md), sección 5).
6. **Integrar en `main`** (P0-2), con un PR.

**Criterios para empezar el desarrollo funcional** ([`CIERRE_CONSOLIDACION_TECNICA.md`](CIERRE_CONSOLIDACION_TECNICA.md), sección 7), al 11/11/2026:

| Criterio | Estado |
|---|---|
| 1. Rama integrada en `mvp-v2`, CI en verde | Cumplido. Falta `main` (P0-2) |
| 2. Una sola base de UAT | Cumplido: São Paulo. Oregón es solo la vuelta atrás |
| 3. Respaldo diario y restauración ensayada | Cumplido (11/11/2026): respaldo diario activo, restauración ensayada en la nube y descifrado con la clave real |
| 4. Cambios funcionales primero en `business/` | Regla vigente |
| 5. Solo migraciones aditivas, `postgres` en verde | Regla vigente |
| 6. Checklist de seguridad y par de vuelta atrás en cada despliegue | Regla vigente. Integrar ya no despliega |
| 7. Los P1 de cada módulo, dentro del módulo | Regla vigente ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md)) |

Se puede empezar el desarrollo funcional, en ramas propias que salgan de `mvp-v2`. Antes de cargar datos reales: revisar la retención de los respaldos, el plan de Supabase (P2-7) y el versionado de fotos (P2-11).

Después empieza el desarrollo funcional, con los criterios de [`CIERRE_CONSOLIDACION_TECNICA.md`](CIERRE_CONSOLIDACION_TECNICA.md), sección 7.

Recordatorio: no hay modo mixto. Los datos creados en PostgreSQL no vuelven a JSON.

## G. Cómo retomar el desarrollo

En una computadora nueva (pasos completos, con PostgreSQL local y `rma_dev`: [`CHECKPOINT_UAT_OPTIMIZADO.md`](CHECKPOINT_UAT_OPTIMIZADO.md), sección 5):

```bash
git clone https://github.com/IsmaelDarruizBI/rt-rma-mvp.git
cd rt-rma-mvp
git switch feat/postgresql-esquema
npm install                         # tooling de business/ y validaciones

cd app/backend
python -m venv .venv                # Python 3.11 o posterior
.venv\Scripts\activate              # Windows
source .venv/bin/activate           # Linux o macOS
pip install -e ".[dev,postgres]"
pytest                              # suite JSON; las de PostgreSQL se saltean
ruff check .
```

**Pruebas de integración con PostgreSQL:**
- Hace falta un PostgreSQL **local** 15 o posterior, con un usuario que pueda crear bases y roles. Se puede instalar nativo o en un contenedor.
- En la máquina de desarrollo original se usó un PostgreSQL 17 embebido (paquete npm `embedded-postgres`), fuera del repositorio. Los comandos están en [`postgresql/CHECKPOINT_A4_HANDOFF.md`](postgresql/CHECKPOINT_A4_HANDOFF.md), sección 11.
- Comando, desde `app/backend/`:

  ```bash
  RMA_TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:5432/postgres pytest tests/postgres
  ```

- La variable se rechaza si no apunta a un servidor local.
- No hace falta Supabase remoto para desarrollar ni para probar.

**Variables de entorno.** No se versiona ningún secreto.
- **Backend:** usa el prefijo `RMA_`. La lista completa y sus valores por defecto están en `app/backend/app/core/config.py` y en la sección «Configuración» de [`app/backend/README.md`](../app/backend/README.md).
- **`RMA_DATABASE_URL`:** solo con `RMA_PERSISTENCIA=postgres`. Nunca se versiona; en Cloud Run sale de Secret Manager (`rma-uat-database-url:latest`).
- **Frontend:** `VITE_API_BASE_URL`, a partir de `app/frontend/.env.example`.

**Antes de una tarea**, leer [`AGENTS.md`](../AGENTS.md) y, según el tema:
- la constitución, en `.specify/memory/constitution.md`;
- `docs/postgresql/`;
- [`sincronizacion-funcional.md`](sincronizacion-funcional.md), si la tarea toca `business/`.
