# Términos y Condiciones v3: borrador para la garantía única por Orden

**Estado: BORRADOR.** Lo aprobó funcionalmente el PO el 15/12/2026 (D-G17 de la [propuesta de garantías](garantias-propuesta-entrega4.md), DEC-AJ-93). **No se carga por migración ni se modifica el UAT.** Se publica desde **Configuración › Términos y condiciones** al desplegar la Entrega 4, como paso de la lista de control de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md) §32.

## Qué cambia respecto de la v2

La v2 (`app/backend/app/datos/terminos_condiciones_v2.json`) tiene 18 apartados. La v3 cambia **solo los apartados 1 y 6**; el resto se copia sin cambios.

| Apartado | v2 | Problema con DEC-AJ-93 | v3 |
|---|---|---|---|
| 1 | «La reparación cuenta con la garantía indicada **para cada trabajo** en este comprobante, con su plazo en días y su fecha de vencimiento, válida exclusivamente sobre el trabajo realizado y/o el repuesto colocado, contada a partir de la fecha de entrega del equipo.» | La garantía ahora es de la Orden, no de cada trabajo | Ver el texto de abajo |
| 6 | «Los equipos que ingresen apagados, bloqueados, sin clave, sin acceso al sistema operativo o sin posibilidad de realizar pruebas funcionales completas, **no cuentan con garantía**, …» | Con el check-in NO OK el equipo recibe la garantía de NO OK (30 días por omisión, D-G2). La v2 dice que no hay garantía (P-08) | Ver el texto de abajo |

Criterios (D-G17 y D-G9):

- **Sin plazos fijos.** El texto no escribe números de días: remite al plazo y al vencimiento indicados en el comprobante. Así la regla (los parámetros generales de Configuración) y el texto no se pueden volver a separar.
- **Cobertura.** Cubre los trabajos realizados y los repuestos colocados en la Orden, no el equipo completo.
- **Sin un circuito nuevo de aprobación del cliente.** El cliente firma los Términos como siempre, en el comprobante.
- **Coherencia del apartado 6** con el check-in NO OK y sus dos causas.

## Texto propuesto

**Apartado 1.**

> La reparación cuenta con la garantía de la Orden indicada en este comprobante, con su plazo en días y su fecha de vencimiento. Cubre exclusivamente los trabajos realizados y los repuestos colocados en esta Orden, y se cuenta a partir de la fecha de entrega del equipo.

**Apartado 6.**

> Cuando el equipo presenta fallas al recibirlo, o no fue posible comprobar su funcionamiento (por ingresar apagado, bloqueado, sin clave, sin acceso al sistema operativo o sin posibilidad de realizar pruebas funcionales completas), la garantía es la reducida que se indica en este comprobante, y no cubre las funciones que no pudieron verificarse al momento del ingreso.

Los demás apartados (2 a 5 y 7 a 18), el encabezado y el pie, idénticos a la v2.

## Cómo se publica (al desplegar)

1. Con Administración, **Configuración › Términos y condiciones › «Nueva versión (a partir de la versión 2)»**: parte de la v2 vigente; reemplazar los apartados 1 y 6 por el texto de arriba.
2. Revisar y apretar **«Publicar versión nueva»**. La versión queda **3**, vigente desde su publicación, con auditoría.
3. Los comprobantes ya emitidos conservan la versión con la que salieron (DEC-AJ-09): no se corrigen hacia atrás.

Si el PO quiere ajustar la redacción, se cambia este borrador antes de publicar. Una corrección posterior es una versión nueva.

## Pendiente

- Revisión legal del texto, si el PO la requiere. No bloquea el despliegue técnico. Mientras la v3 no se publique, los comprobantes nuevos salen con la v2: el apartado 6 seguiría diciendo «no cuentan con garantía» junto a una garantía de NO OK. Por eso la publicación forma parte del despliegue (§32).
