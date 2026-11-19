-- Tablets y relojes pueden guardarse sin IMEI con un código interno
-- secuencial (TAB-000001 / REL-000001) en la misma columna devices.imei.
ALTER TABLE devices DROP CONSTRAINT IF EXISTS devices_imei_chk;
ALTER TABLE devices
    ADD CONSTRAINT devices_imei_chk
    CHECK (imei ~ '^[0-9]{15}$' OR imei ~ '^(TAB|REL)-[0-9]{6}$');

-- El reingreso de equipos vendidos queda registrado como evento propio.
ALTER TABLE device_events DROP CONSTRAINT IF EXISTS device_events_type_chk;
ALTER TABLE device_events
    ADD CONSTRAINT device_events_type_chk CHECK (event_type IN (
        'ingreso', 'compra', 'etiqueta', 'servicio', 'retorno', 'contacto',
        'prestamo', 'recepcion', 'devolucion', 'venta', 'anulacion',
        'ajuste', 'cambio_estado', 'reingreso', 'otro'
    ));
