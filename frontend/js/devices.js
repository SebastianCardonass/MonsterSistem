/* Dispositivos: selección, estado y pruebas de impresoras y escáner */
(function (window, document) {
  'use strict';

  const App = window.App;
  const TYPES = ['thermal_printer', 'label_printer', 'scanner'];

  const CONNECTION_LABELS = {
    usb: 'USB',
    serial: 'Serial',
    bluetooth: 'Bluetooth',
    system: 'Sistema',
    keyboard: 'Teclado',
    hid: 'HID',
    manual: 'Manual',
  };

  const local = {
    saved: {},
    current: {},
    options: {},
    detected: { usb: [], serial: [], hid: [] },
    picked: {},
    scannerStartedAt: 0,
    busy: {},
  };

  function el(id) {
    return document.getElementById(id);
  }

  function card(type) {
    return document.querySelector('[data-device-card="' + type + '"]');
  }

  function role(type, name) {
    const node = card(type);
    return node ? node.querySelector('[data-role="' + name + '"]') : null;
  }

  function setText(type, name, value) {
    const node = role(type, name);
    if (node) node.textContent = value;
  }

  function setFeedback(type, message, kind) {
    const node = role(type, 'feedback');
    if (!node) return;
    node.textContent = message || '';
    node.className = 'form-hint' + (kind ? ' is-' + kind : '');
  }

  function setBusy(type, busy) {
    local.busy[type] = busy;
    const node = card(type);
    if (!node) return;
    node.querySelectorAll('button').forEach(function (button) {
      button.disabled = busy;
    });
    node.classList.toggle('is-busy', busy);
  }

  function hex(value) {
    if (value === null || value === undefined) return '----';
    return String(value).toUpperCase().padStart(4, '0');
  }

  function slug(value) {
    return String(value || '')
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 60) || 'dispositivo';
  }

  function connectionLabel(type) {
    return CONNECTION_LABELS[type] || type || '—';
  }

  function isPrinter(type) {
    return type === 'thermal_printer' || type === 'label_printer';
  }

  // -----------------------------------------------------------------------
  // Descriptores de dispositivos
  // -----------------------------------------------------------------------
  function systemPrinter() {
    return {
      display_name: 'Impresora instalada en Windows (diálogo del sistema)',
      connection_type: 'system',
      device_key: 'system:system-printer',
      metadata: { detected_by: 'system_dialog' },
    };
  }

  function keyboardScanner() {
    return {
      display_name: 'Escáner USB tipo teclado',
      connection_type: 'keyboard',
      device_key: 'keyboard:keyboard-wedge',
      metadata: { detected_by: 'keyboard_wedge' },
    };
  }

  function defaultOptions(type) {
    return isPrinter(type) ? [systemPrinter()] : [keyboardScanner()];
  }

  function usbDescriptor(device) {
    const vendor = device.vendorId || 0;
    const product = device.productId || 0;
    const serial = device.serialNumber || '';
    return {
      display_name: device.productName || ('Dispositivo USB ' + hex(vendor) + ':' + hex(product)),
      connection_type: 'usb',
      device_key: 'usb:' + vendor + ':' + product + ':' + (serial || '0'),
      vendor_id: vendor,
      product_id: product,
      serial_number: serial,
      metadata: { detected_by: 'webusb' },
    };
  }

  function serialDescriptor(port, index) {
    const info = (port && typeof port.getInfo === 'function') ? port.getInfo() : {};
    const vendor = info.usbVendorId || 0;
    const product = info.usbProductId || 0;
    return {
      display_name: 'Puerto serial ' + hex(vendor) + ':' + hex(product),
      connection_type: 'serial',
      device_key: 'serial:' + vendor + ':' + product + ':' + index,
      vendor_id: vendor,
      product_id: product,
      metadata: { detected_by: 'web_serial', port_index: index },
    };
  }

  function hidDescriptor(device) {
    const vendor = device.vendorId || 0;
    const product = device.productId || 0;
    return {
      display_name: device.productName || ('Dispositivo HID ' + hex(vendor) + ':' + hex(product)),
      connection_type: 'hid',
      device_key: 'hid:' + vendor + ':' + product + ':' + (device.serialNumber || '0'),
      vendor_id: vendor,
      product_id: product,
      serial_number: device.serialNumber || '',
      metadata: { detected_by: 'web_hid' },
    };
  }

  function savedDescriptor(saved) {
    if (!saved) return null;
    return {
      display_name: saved.display_name,
      connection_type: saved.connection_type,
      device_key: saved.device_key,
      vendor_id: saved.vendor_id,
      product_id: saved.product_id,
      serial_number: saved.serial_number,
      metadata: saved.metadata || {},
    };
  }

  function descriptorKey(descriptor) {
    return descriptor ? descriptor.device_key : '';
  }

  function dedupe(list) {
    const seen = {};
    return list.filter(function (item) {
      const key = descriptorKey(item);
      if (!key || seen[key]) return false;
      seen[key] = true;
      return true;
    });
  }

  function optionsFor(type) {
    const detected = (local.detected.usb || []).map(usbDescriptor)
      .concat((local.detected.serial || []).map(serialDescriptor))
      .concat((local.detected.hid || []).map(hidDescriptor));
    const saved = savedDescriptor(local.saved[type]);
    const list = defaultOptions(type).concat(detected);
    if (saved) list.push(saved);
    return dedupe(list);
  }

  function optionLabel(descriptor) {
    return '[' + connectionLabel(descriptor.connection_type) + '] ' + descriptor.display_name;
  }

  // -----------------------------------------------------------------------
  // Estado en vivo
  // -----------------------------------------------------------------------
  function usbMatches(descriptor) {
    return (local.detected.usb || []).some(function (device) {
      if (descriptor.serial_number && device.serialNumber) {
        return device.serialNumber === descriptor.serial_number;
      }
      return Number(device.vendorId || 0) === Number(descriptor.vendor_id || 0) &&
        Number(device.productId || 0) === Number(descriptor.product_id || 0);
    });
  }

  function serialMatches(descriptor) {
    return (local.detected.serial || []).some(function (port) {
      const info = (port && typeof port.getInfo === 'function') ? port.getInfo() : {};
      return Number(info.usbVendorId || 0) === Number(descriptor.vendor_id || 0) &&
        Number(info.usbProductId || 0) === Number(descriptor.product_id || 0);
    });
  }

  function hidMatches(descriptor) {
    return (local.detected.hid || []).some(function (device) {
      if (descriptor.serial_number && device.serialNumber) {
        return device.serialNumber === descriptor.serial_number;
      }
      return Number(device.vendorId || 0) === Number(descriptor.vendor_id || 0) &&
        Number(device.productId || 0) === Number(descriptor.product_id || 0);
    });
  }

  function liveStatus(descriptor) {
    if (!descriptor) return 'none';
    if (descriptor.connection_type === 'usb') return usbMatches(descriptor) ? 'connected' : 'missing';
    if (descriptor.connection_type === 'serial') return serialMatches(descriptor) ? 'connected' : 'missing';
    if (descriptor.connection_type === 'hid') return hidMatches(descriptor) ? 'connected' : 'missing';
    return 'selected';
  }

  function renderStatus(type) {
    const saved = local.saved[type];
    const descriptor = local.current[type] || savedDescriptor(saved);
    const badge = role(type, 'status');
    const dot = role(type, 'status-dot');
    const status = liveStatus(descriptor);

    let badgeText = 'Sin seleccionar';
    let badgeClass = 'badge';
    let title = 'Sin dispositivo seleccionado';
    let detail = 'Detecta o elige una opción para empezar.';

    if (descriptor) {
      if (status === 'connected') {
        badgeText = 'Conectado';
        badgeClass = 'badge badge-active';
        title = 'Conectado y listo para usar';
        detail = 'El navegador está detectando este equipo en este momento.';
      } else if (status === 'missing') {
        badgeText = 'No detectado';
        badgeClass = 'badge badge-warning';
        title = 'Guardado, pero no detectado ahora';
        detail = descriptor.connection_type === 'usb'
          ? 'Windows controla esta impresora con su driver, así que el navegador ya no puede verla. Para imprimir usa «Impresora instalada en Windows».'
          : 'Conecta el equipo y pulsa Actualizar estado. También puedes volver a detectarlo.';
      } else {
        badgeText = 'Seleccionado';
        badgeClass = 'badge badge-info';
        title = 'Selección guardada';
        detail = descriptor.connection_type === 'system'
          ? 'Se usará el diálogo de impresión del navegador para elegir la impresora.'
          : descriptor.connection_type === 'keyboard'
            ? 'El escáner funciona como teclado; verifica con la prueba de lectura.'
            : 'Verifica el equipo con la prueba correspondiente.';
      }
    }

    if (badge) {
      badge.textContent = badgeText;
      badge.className = badgeClass;
    }
    if (dot) {
      dot.className = 'device-status-dot is-' + status;
    }
    setText(type, 'status-title', title);
    setText(type, 'status-detail', detail);
  }

  function renderMeta(type) {
    const saved = local.saved[type];
    setText(type, 'last-connected', saved ? App.formatDateTime(saved.last_connected_at) : '—');
    setText(type, 'last-tested', saved ? App.formatDateTime(saved.last_tested_at) : '—');
    setText(type, 'connection', saved ? connectionLabel(saved.connection_type) : '—');
  }

  function renderOptions(type) {
    const select = role(type, 'select');
    if (!select) return;
    const options = optionsFor(type);
    local.options[type] = options;
    const current = local.current[type] || savedDescriptor(local.saved[type]);
    const currentKey = descriptorKey(current);

    select.innerHTML = ['<option value="">Selecciona un equipo…</option>']
      .concat(options.map(function (option) {
        return '<option value="' + App.escapeHtml(option.device_key) + '">' +
          App.escapeHtml(optionLabel(option)) + '</option>';
      }))
      .join('');

    const exists = !!currentKey && options.some(function (option) {
      return option.device_key === currentKey;
    });
    const alive = !!current && liveStatus(current) !== 'missing';
    /* Se respeta lo guardado o detectado mientras el navegador lo siga viendo.
       Solo se cae al diálogo del sistema si la impresora guardada ya no está
       visible (driver de Windows) o si no hay nada guardado. Si el usuario
       eligió el equipo a mano, su elección manda. */
    const keep = exists && (alive || local.picked[type] || !isPrinter(type));

    if (keep) {
      select.value = currentKey;
    } else if (isPrinter(type) && !local.picked[type]) {
      select.value = 'system:system-printer';
      local.current[type] = systemPrinter();
    } else {
      select.value = '';
      local.current[type] = null;
    }

    const hint = role(type, 'select-hint');
    if (hint) {
      if (type === 'scanner') {
        hint.textContent = (local.detected.hid || []).length
          ? 'Escáneres HID autorizados y escáner tipo teclado disponibles.'
          : 'La mayoría de escáneres USB funcionan como teclado; también puedes detectar HID.';
      } else {
        const total = (local.detected.usb || []).length + (local.detected.serial || []).length;
        hint.textContent = total
          ? total + ' equipo(s) detectado(s). Elige uno o usa la impresora instalada en Windows.'
          : 'Windows no muestra las impresoras USB al navegador porque las controla su driver. Usa «Impresora instalada en Windows»: al imprimir eliges el equipo en el diálogo.';
      }
    }
  }

  function render(type) {
    const saved = local.saved[type];
    if (!local.current[type]) local.current[type] = savedDescriptor(saved);
    renderOptions(type);
    renderStatus(type);
    renderMeta(type);
  }

  function renderAll() {
    TYPES.forEach(render);
  }

  // -----------------------------------------------------------------------
  // Datos
  // -----------------------------------------------------------------------
  function applySaved(devices) {
    local.saved = {};
    TYPES.forEach(function (type) {
      local.saved[type] = (devices && devices[type]) || null;
      if (!local.current[type] && local.saved[type]) {
        local.current[type] = savedDescriptor(local.saved[type]);
      }
    });
  }

  async function loadSaved() {
    const data = await App.api('/api/devices');
    applySaved((data && data.devices) || {});
    renderAll();
    return data;
  }

  async function refreshLive() {
    const tasks = [];
    if (navigator.usb && typeof navigator.usb.getDevices === 'function') {
      tasks.push(navigator.usb.getDevices().then(function (list) {
        local.detected.usb = list || [];
      }).catch(function () {
        local.detected.usb = [];
      }));
    }
    if (navigator.serial && typeof navigator.serial.getPorts === 'function') {
      tasks.push(navigator.serial.getPorts().then(function (list) {
        local.detected.serial = list || [];
      }).catch(function () {
        local.detected.serial = [];
      }));
    }
    if (navigator.hid && typeof navigator.hid.getDevices === 'function') {
      tasks.push(navigator.hid.getDevices().then(function (list) {
        local.detected.hid = list || [];
      }).catch(function () {
        local.detected.hid = [];
      }));
    }
    await Promise.all(tasks);
    renderAll();
  }

  function currentDescriptor(type) {
    const select = role(type, 'select');
    const key = select ? select.value : '';
    if (key) {
      const found = (local.options[type] || []).find(function (option) {
        return option.device_key === key;
      });
      if (found) {
        const nameInput = role(type, 'name');
        const name = nameInput ? nameInput.value.trim() : '';
        return Object.assign({}, found, {
          display_name: name || found.display_name,
        });
      }
    }
    const nameInput = role(type, 'name');
    const name = nameInput ? nameInput.value.trim() : '';
    if (name) {
      return {
        display_name: name,
        connection_type: 'manual',
        device_key: 'manual:' + slug(name),
        metadata: { detected_by: 'manual' },
      };
    }
    return local.current[type] || savedDescriptor(local.saved[type]);
  }

  function needsSave(type, descriptor) {
    const saved = local.saved[type];
    if (!saved || !descriptor) return true;
    return saved.device_key !== descriptor.device_key ||
      saved.display_name !== descriptor.display_name ||
      saved.connection_type !== descriptor.connection_type;
  }

  async function saveDevice(type, options) {
    const opts = options || {};
    const descriptor = currentDescriptor(type);
    if (!descriptor) {
      setFeedback(type, 'Elige o detecta un equipo antes de guardar.', 'error');
      return null;
    }
    setBusy(type, true);
    if (!opts.silent) setFeedback(type, 'Guardando selección…');
    try {
      const body = {
        display_name: descriptor.display_name,
        connection_type: descriptor.connection_type,
        device_key: descriptor.device_key,
        vendor_id: descriptor.vendor_id,
        product_id: descriptor.product_id,
        serial_number: descriptor.serial_number,
        metadata: descriptor.metadata || {},
        connected: !!opts.connected,
        tested: !!opts.tested,
      };
      const saved = await App.api('/api/devices/' + type, {
        method: 'PUT',
        body: body,
      });
      local.saved[type] = saved;
      local.current[type] = savedDescriptor(saved);
      render(type);
      if (!opts.silent) {
        setFeedback(type, 'Selección guardada. Ya puedes probar el equipo.', 'ok');
        App.toast('Dispositivo guardado.', 'success');
      }
      return saved;
    } catch (error) {
      setFeedback(type, 'No se pudo guardar la selección.', 'error');
      if (!opts.silent) await App.showError(error);
      return null;
    } finally {
      setBusy(type, false);
    }
  }

  async function ensureSaved(type) {
    const descriptor = currentDescriptor(type);
    if (!local.saved[type] || needsSave(type, descriptor)) {
      return saveDevice(type, { silent: true });
    }
    return local.saved[type];
  }

  async function markTested(type, metadata, connected) {
    try {
      const saved = await App.api('/api/devices/' + type + '/tested', {
        method: 'POST',
        body: {
          connected: connected !== false,
          metadata: metadata || {},
        },
      });
      local.saved[type] = saved;
      local.current[type] = savedDescriptor(saved);
      render(type);
      return saved;
    } catch (error) {
      if (error && error.status !== 404) await App.showError(error);
      return null;
    }
  }

  // -----------------------------------------------------------------------
  // Detección
  // -----------------------------------------------------------------------
  async function detectUSB(type) {
    if (!navigator.usb || typeof navigator.usb.requestDevice !== 'function') {
      setFeedback(type, 'Este navegador no permite detectar USB. Usa la impresora del sistema.', 'error');
      return;
    }
    setBusy(type, true);
    setFeedback(type, 'Selecciona la impresora en la ventana del navegador…');
    let requested = null;
    try {
      requested = await navigator.usb.requestDevice({
        filters: [{ classCode: 7 }, { classCode: 0xff }],
      });
    } catch (error) {
      if (error && error.name === 'NotFoundError') {
        setFeedback(type, 'Es normal: el navegador no ve impresoras USB que Windows ya controla con su driver. Usa «Impresora instalada en Windows» y elige el equipo en el diálogo.');
      } else if (error && error.name === 'SecurityError') {
        setFeedback(type, 'Chrome o Edge debe abrirse en HTTPS o localhost para detectar USB.', 'error');
      } else {
        setFeedback(type, 'No se pudo abrir el selector USB. Usa «Impresora instalada en Windows».', 'error');
      }
    }

    try {
      const list = await navigator.usb.getDevices();
      local.detected.usb = list || [];
      if (requested && !local.detected.usb.some(function (device) {
        return device === requested;
      })) {
        local.detected.usb = local.detected.usb.concat([requested]);
      }
      const descriptor = requested ? usbDescriptor(requested) : null;
      if (descriptor) {
        local.current[type] = descriptor;
        const nameInput = role(type, 'name');
        if (nameInput && !nameInput.value.trim()) nameInput.value = descriptor.display_name;
        setFeedback(type, 'Equipo USB autorizado: ' + descriptor.display_name, 'ok');
      } else if (local.detected.usb.length) {
        setFeedback(type, local.detected.usb.length + ' equipo(s) USB ya autorizado(s).', 'ok');
      }
      render(type);
    } catch (error) {
      setFeedback(type, 'No se pudo leer la lista USB autorizada.', 'error');
    } finally {
      setBusy(type, false);
    }
  }

  async function detectSerial(type) {
    if (!navigator.serial || typeof navigator.serial.requestPort !== 'function') {
      setFeedback(type, 'Este navegador no permite detectar puertos seriales. Usa la impresora del sistema.', 'error');
      return;
    }
    setBusy(type, true);
    setFeedback(type, 'Selecciona el puerto serial en la ventana del navegador…');
    let requested = null;
    try {
      requested = await navigator.serial.requestPort();
    } catch (error) {
      if (error && error.name === 'NotFoundError') {
        setFeedback(type, 'No se autorizó ningún puerto serial. Puedes intentarlo de nuevo.', 'error');
      } else if (error && error.name === 'SecurityError') {
        setFeedback(type, 'Chrome o Edge debe abrirse en HTTPS o localhost para detectar serial.', 'error');
      } else {
        setFeedback(type, 'No se pudo abrir el selector serial.', 'error');
      }
    }

    try {
      const list = await navigator.serial.getPorts();
      local.detected.serial = list || [];
      if (requested && !local.detected.serial.some(function (port) {
        return port === requested;
      })) {
        local.detected.serial = local.detected.serial.concat([requested]);
      }
      const index = requested ? Math.max(0, local.detected.serial.indexOf(requested)) : -1;
      const descriptor = requested ? serialDescriptor(requested, index) : null;
      if (descriptor) {
        local.current[type] = descriptor;
        const nameInput = role(type, 'name');
        if (nameInput && !nameInput.value.trim()) nameInput.value = descriptor.display_name;
        setFeedback(type, 'Puerto serial autorizado: ' + descriptor.display_name, 'ok');
      } else if (local.detected.serial.length) {
        setFeedback(type, local.detected.serial.length + ' puerto(s) seriales ya autorizados.', 'ok');
      }
      render(type);
    } catch (error) {
      setFeedback(type, 'No se pudo leer la lista de puertos seriales.', 'error');
    } finally {
      setBusy(type, false);
    }
  }

  async function detectHID(type) {
    if (!navigator.hid || typeof navigator.hid.requestDevice !== 'function') {
      setFeedback(type, 'Este navegador no permite detectar HID. Usa el escáner tipo teclado.', 'error');
      return;
    }
    setBusy(type, true);
    setFeedback(type, 'Selecciona el escáner en la ventana del navegador…');
    let requested = null;
    try {
      const selected = await navigator.hid.requestDevice({
        filters: [{ usagePage: 0x01, usage: 0x06 }],
      });
      requested = (selected && selected[0]) || null;
    } catch (error) {
      if (error && error.name === 'NotFoundError') {
        setFeedback(type, 'No se autorizó ningún escáner HID. Puedes intentarlo de nuevo.', 'error');
      } else if (error && error.name === 'SecurityError') {
        setFeedback(type, 'Chrome o Edge debe abrirse en HTTPS o localhost para detectar HID.', 'error');
      } else {
        setFeedback(type, 'No se pudo abrir el selector HID. Usa el escáner tipo teclado.', 'error');
      }
    }

    try {
      const list = await navigator.hid.getDevices();
      local.detected.hid = list || [];
      if (requested && !local.detected.hid.some(function (device) {
        return device === requested;
      })) {
        local.detected.hid = local.detected.hid.concat([requested]);
      }
      const descriptor = requested ? hidDescriptor(requested) : null;
      if (descriptor) {
        local.current[type] = descriptor;
        const nameInput = role(type, 'name');
        if (nameInput && !nameInput.value.trim()) nameInput.value = descriptor.display_name;
        setFeedback(type, 'Escáner HID autorizado: ' + descriptor.display_name, 'ok');
      } else if (local.detected.hid.length) {
        setFeedback(type, local.detected.hid.length + ' dispositivo(s) HID ya autorizado(s).', 'ok');
      }
      render(type);
    } catch (error) {
      setFeedback(type, 'No se pudo leer la lista HID autorizada.', 'error');
    } finally {
      setBusy(type, false);
    }
  }

  // -----------------------------------------------------------------------
  // Verificación y pruebas
  // -----------------------------------------------------------------------
  function findUSB(descriptor) {
    return (local.detected.usb || []).find(function (device) {
      if (descriptor.serial_number && device.serialNumber) {
        return device.serialNumber === descriptor.serial_number;
      }
      return Number(device.vendorId || 0) === Number(descriptor.vendor_id || 0) &&
        Number(device.productId || 0) === Number(descriptor.product_id || 0);
    });
  }

  function findSerial(descriptor) {
    return (local.detected.serial || []).find(function (port) {
      const info = (port && typeof port.getInfo === 'function') ? port.getInfo() : {};
      return Number(info.usbVendorId || 0) === Number(descriptor.vendor_id || 0) &&
        Number(info.usbProductId || 0) === Number(descriptor.product_id || 0);
    });
  }

  function findHID(descriptor) {
    return (local.detected.hid || []).find(function (device) {
      if (descriptor.serial_number && device.serialNumber) {
        return device.serialNumber === descriptor.serial_number;
      }
      return Number(device.vendorId || 0) === Number(descriptor.vendor_id || 0) &&
        Number(device.productId || 0) === Number(descriptor.product_id || 0);
    });
  }

  async function verifyConnection(type) {
    const descriptor = currentDescriptor(type);
    if (!descriptor) {
      setFeedback(type, 'Elige un equipo antes de verificar.', 'error');
      return;
    }
    if (['system', 'keyboard', 'manual'].indexOf(descriptor.connection_type) !== -1) {
      setFeedback(type, 'Este tipo de equipo se verifica con la prueba de impresión o de escaneo.', 'ok');
      return;
    }

    setBusy(type, true);
    setFeedback(type, 'Abriendo el equipo para verificar la conexión…');
    try {
      if (descriptor.connection_type === 'usb') {
        const device = findUSB(descriptor);
        if (!device) throw new Error('El equipo USB no está autorizado o no está conectado.');
        await device.open();
        await device.close();
      } else if (descriptor.connection_type === 'serial') {
        const port = findSerial(descriptor);
        if (!port) throw new Error('El puerto serial no está autorizado o no está conectado.');
        await port.open({ baudRate: 9600 });
        await port.close();
      } else if (descriptor.connection_type === 'hid') {
        const device = findHID(descriptor);
        if (!device) throw new Error('El dispositivo HID no está autorizado o no está conectado.');
        await device.open();
        await device.close();
      }
      const saved = await saveDevice(type, { silent: true, connected: true });
      if (saved) {
        setFeedback(type, 'Conexión verificada correctamente.', 'ok');
        App.toast('Conexión verificada.', 'success');
      }
    } catch (error) {
      const message = (error && error.message) || 'No se pudo abrir el equipo.';
      setFeedback(type, message + ' Revisa el cable y vuelve a detectarlo.', 'error');
    } finally {
      setBusy(type, false);
    }
  }

  function testPrint(type) {
    ensureSaved(type).then(function (saved) {
      if (!saved) return;
      const width = type === 'thermal_printer'
        ? (Number(App.state.config.ticket_width_mm) === 58 ? 58 : 80)
        : 50;
      const url = '/dispositivos/prueba?type=' + encodeURIComponent(type) +
        '&name=' + encodeURIComponent(saved.display_name) +
        '&width=' + width + '&auto=1';
      const opened = window.open(url, '_blank');
      if (!opened) {
        setFeedback(type, 'El navegador bloqueó la ventana. Permite las ventanas emergentes para probar.', 'error');
        return;
      }
      try {
        opened.opener = null;
      } catch (error) {
        /* El navegador puede impedir cambiar opener; la pestaña ya está abierta. */
      }
      setFeedback(type, 'Se abrió la prueba. Elige la impresora en el diálogo del sistema.', 'ok');
      window.setTimeout(function () {
        loadSaved().catch(function () {});
      }, 4000);
    });
  }

  function focusScannerTest() {
    const input = el('scanner-test-input');
    if (!input) return;
    input.focus();
    input.select();
    local.scannerStartedAt = 0;
    const result = role('scanner', 'test-result');
    if (result) {
      result.textContent = 'Escanea un código ahora. El cursor debe estar en la casilla.';
      result.className = 'form-hint';
    }
  }

  async function testScanner() {
    const saved = await ensureSaved('scanner');
    if (!saved) return;
    focusScannerTest();
    setFeedback('scanner', 'Prueba iniciada: escanea un código en la casilla.', 'ok');
  }

  async function onScannerKeydown(event) {
    const input = event.currentTarget;
    if (!local.scannerStartedAt) local.scannerStartedAt = Date.now();
    if (event.key !== 'Enter') return;
    event.preventDefault();
    const code = input.value.trim();
    const elapsed = local.scannerStartedAt ? Date.now() - local.scannerStartedAt : 0;
    local.scannerStartedAt = 0;
    if (!code) {
      setFeedback('scanner', 'No se leyó ningún código. Intenta de nuevo.', 'error');
      return;
    }

    const result = role('scanner', 'test-result');
    if (result) {
      result.textContent = 'Código leído: ' + code + ' · ' + code.length + ' caracteres · ' + elapsed + ' ms';
      result.className = 'form-hint is-ok';
    }

    const saved = await ensureSaved('scanner');
    if (!saved) return;
    await markTested('scanner', {
      test_code: code.slice(0, 120),
      code_length: code.length,
      elapsed_ms: elapsed,
      method: 'keyboard_wedge',
    }, true);
    setFeedback('scanner', 'Escaneo verificado. El escáner funciona como teclado.', 'ok');
    App.toast('Escáner verificado.', 'success');
    input.value = '';
    input.focus();
  }

  async function removeDevice(type) {
    const saved = local.saved[type];
    if (!saved) {
      setFeedback(type, 'No hay una selección guardada para quitar.', 'error');
      return;
    }
    const confirmed = await App.confirm({
      title: '¿Quitar la selección?',
      text: 'Se borrará el equipo guardado para ' + (isPrinter(type) ? 'esta impresora' : 'este escáner') + '.',
      confirmText: 'Sí, quitar',
      cancelText: 'Cancelar',
      icon: 'warning',
    });
    if (!confirmed) return;

    setBusy(type, true);
    try {
      await App.api('/api/devices/' + type, { method: 'DELETE' });
      local.saved[type] = null;
      local.current[type] = null;
      local.picked[type] = false;
      const select = role(type, 'select');
      if (select) select.value = '';
      const nameInput = role(type, 'name');
      if (nameInput) nameInput.value = '';
      render(type);
      setFeedback(type, 'Selección eliminada.', 'ok');
      App.toast('Dispositivo quitado.', 'success');
    } catch (error) {
      setFeedback(type, 'No se pudo quitar la selección.', 'error');
      await App.showError(error);
    } finally {
      setBusy(type, false);
    }
  }

  // -----------------------------------------------------------------------
  // Eventos
  // -----------------------------------------------------------------------
  function bindCard(type) {
    const node = card(type);
    if (!node) return;

    const select = role(type, 'select');
    if (select) {
      select.addEventListener('change', function () {
        const key = select.value;
        const found = (local.options[type] || []).find(function (option) {
          return option.device_key === key;
        });
        local.current[type] = found || null;
        local.picked[type] = true;
        const nameInput = role(type, 'name');
        if (nameInput) nameInput.value = found ? found.display_name : '';
        setFeedback(type, '');
        renderStatus(type);
      });
    }

    const nameInput = role(type, 'name');
    if (nameInput) {
      nameInput.addEventListener('input', App.debounce(function () {
        const current = local.current[type];
        if (current) {
          current.display_name = nameInput.value.trim() || current.display_name;
        }
        renderStatus(type);
      }, 150));
    }

    const detectUsb = role(type, 'detect-usb');
    if (detectUsb) detectUsb.addEventListener('click', function () { detectUSB(type); });

    const detectSerial = role(type, 'detect-serial');
    if (detectSerial) detectSerial.addEventListener('click', function () { detectSerial(type); });

    const detectHid = role(type, 'detect-hid');
    if (detectHid) detectHid.addEventListener('click', function () { detectHID(type); });

    const save = role(type, 'save');
    if (save) save.addEventListener('click', function () { saveDevice(type); });

    const verify = role(type, 'verify');
    if (verify) verify.addEventListener('click', function () { verifyConnection(type); });

    const test = role(type, 'test');
    if (test) {
      test.addEventListener('click', function () {
        if (type === 'scanner') testScanner();
        else testPrint(type);
      });
    }

    const remove = role(type, 'remove');
    if (remove) remove.addEventListener('click', function () { removeDevice(type); });
  }

  function bindScannerInput() {
    const input = el('scanner-test-input');
    if (input) input.addEventListener('keydown', onScannerKeydown);

    function testCam() {
      App.openCameraScanner(function (code) {
        if (input) input.value = code;
        const result = role('scanner', 'test-result');
        if (result) {
          result.textContent = '¡Lectura de cámara exitosa! Código detectado: ' + code;
          result.className = 'form-hint text-success';
        }
        App.toast('Código leído con éxito: ' + code, 'success');
      }, { title: 'Prueba de escáner con cámara móvil', targetInput: '#scanner-test-input' }).catch(function (err) {
        console.warn('Camera scanner:', err);
      });
    }

    const camBtn = el('btn-devices-cam-test');
    if (camBtn) camBtn.addEventListener('click', testCam);
    const camIcon = el('btn-devices-cam-icon');
    if (camIcon) camIcon.addEventListener('click', testCam);
  }

  function updateBrowserNote() {
    const note = el('devices-browser-note');
    if (!note) return;
    const secure = window.isSecureContext || window.location.hostname === 'localhost';
    const parts = [];
    parts.push(navigator.usb ? 'WebUSB activo' : 'WebUSB no disponible');
    parts.push(navigator.serial ? 'Web Serial activo' : 'Web Serial no disponible');
    parts.push(navigator.hid ? 'WebHID activo' : 'WebHID no disponible');
    const authorized = (local.detected.usb || []).length + (local.detected.serial || []).length;
    parts.push(authorized ? authorized + ' equipo(s) autorizado(s)' : 'ningún equipo USB autorizado');
    if (!secure) parts.push('Abre el sistema en HTTPS o localhost para detectar equipos');
    note.innerHTML = '<span><strong>Detección del navegador.</strong> ' +
      App.escapeHtml(parts.join(' · ')) +
      '. Las impresoras USB instaladas en Windows no aparecen aquí: el driver de impresión las reserva. ' +
      'La selección se guarda por usuario y la impresión siempre sale por el diálogo del sistema.</span>';
    if (!secure || (!navigator.usb && !navigator.serial && !navigator.hid)) {
      note.classList.add('notice-warning');
    }
  }

  async function refreshAll() {
    const button = el('btn-devices-refresh');
    if (button) button.disabled = true;
    try {
      await refreshLive();
      await loadSaved();
      App.toast('Estado actualizado.', 'success');
    } catch (error) {
      await App.showError(error);
    } finally {
      if (button) button.disabled = false;
    }
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('devices'))) return;

    TYPES.forEach(bindCard);
    bindScannerInput();
    updateBrowserNote();

    const refresh = el('btn-devices-refresh');
    if (refresh) refresh.addEventListener('click', refreshAll);

    try {
      await refreshLive();
      await loadSaved();
      updateBrowserNote();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
