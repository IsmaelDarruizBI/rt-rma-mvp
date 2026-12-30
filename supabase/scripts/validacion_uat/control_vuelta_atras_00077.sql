-- Rosario Tecno RMA — control previo a una vuelta atrás a 00077-tuz
-- (despliegue conjunto de P-50, DEC-AJ-98, P-51, P2-47, REQ024, REQ025,
-- REQ027 y C-02). docs/DESPLIEGUE_UAT.md, sección 37.3.
--
-- Solo lectura. Se corre en el momento de mover el tráfico. LOS SIETE
-- tienen que dar 0 para volver a 00077-tuz; si alguno no da 0, la vuelta
-- atrás es la revisión de contingencia (tres interruptores apagados).
-- Que la tabla de reclasificaciones esté vacía no alcanza: siguen valiendo
-- las cuatro verificaciones de la sección 36.3.

begin transaction read only;
select
  -- 36.3 (P-50, DEC-AJ-98 y REQ023): el backend anterior no las lee.
  (select count(*) from rma.decision_cliente where origen = 'AUTOMATICA') as autorizaciones_automaticas,
  (select count(*) from rma.edicion_administrativa) as ediciones_administrativas,
  (select count(*) from rma.detalle where cancelacion_origen = 'CORRECCION_ADMINISTRATIVA') as detalles_por_correccion,
  (select count(*) from rma.movimiento_inventario where tipo = 'CONSUMO_POR_CORRECCION') as consumos_por_correccion,
  -- REQ025: el backend anterior tomaría la Orden de origen como señal de
  -- garantía (leyenda de garantía en una Orden de Recepción nueva).
  (select count(*) from rma.reclasificacion_orden) as reclasificaciones,
  (select count(*) from rma.orden where origen = 'CLIENTE_EXTERNO' and orden_origen_id is not null) as ordenes_reclasificadas,
  (select count(*) from rma.evento_negocio ev join rma.tipo_evento t on t.id = ev.tipo_evento_id
    where t.codigo = 'EV-REP-054') as eventos_de_reclasificacion;
commit;
