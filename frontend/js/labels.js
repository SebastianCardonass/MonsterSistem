/* Etiquetas Code128: selección, vista previa e impresión */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    config: null,
    candidates: [],
    selected: new Map(),
    size: null,
    repairTypes: [],
  };

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const node = el(id);
    if (node) node.textContent = value;
  }

  function storeId() {
    return App.currentStoreId();
  }

  function keyOf(candidate) {
    return candidate.type + ':' + candidate.id;
  }

  function selectedItems() {
    return Array.from(local.selected.values());
  }

  function copyCount() {
    const value = Number(el('label-copies').value || 1);
    if (!Number.isInteger(value) || value < 1) return 1;
    return Math.min(value, 100);
  }

  function findSize(code) {
    if (!local.config) return null;
    return local.config.sizes.find(function (size) {
      return size.code === code;
    }) || local.config.sizes[0];
  }

  function renderSizeOptions() {
    const select = el('label-size');
    if (!select || !local.config) return;
    select.innerHTML = local.config.sizes.map(function (size) {
      const selected = size.code === local.config.default_size ? ' selected' : '';
      return '<option value="' + size.code + '"' + selected + '>' +
        App.escapeHtml(size.label) + '</option>';
    }).join('');
    local.size = findSize(select.value);
    setText('label-preview-hint', 'Tamaño ' + local.size.label + ' · Code128 · ' +
      local.config.sizes.length + ' formatos disponibles.');
  }

  function isProcessLabel(candidate) {
    if (!candidate) return false;
    if (candidate.type !== 'device' && candidate.type !== 'order') return false;
    if (candidate.forceMode === 'process') return true;
    if (candidate.forceMode === 'sale') return false;
    return Boolean(candidate.repair_pending) || candidate.status === 'en_servicio';
  }

  function processLabelHtml(candidate, size) {
    const storeName = (candidate.store_name || 'Monster Manizales').toUpperCase();
    const repairTypeName = (candidate.repair_type_name || candidate.repair_type || 'Cambio de pantalla').toUpperCase();
    const brand = candidate.brand || '';
    const model = candidate.model || candidate.name || '';
    const title = (brand + ' ' + model).trim() || candidate.title || 'Dispositivo';
    const serialLabel = candidate.serial_label || 'IMEI';
    const serialValue = candidate.imei || candidate.barcode || '';
    const details = [
      candidate.color,
      candidate.memory_gb ? candidate.memory_gb + ' GB' : ''
    ].filter(Boolean).join(' · ');

    const parts = [
      '<div class="label-process-header">',
      '  <div class="label-process-store">' + App.escapeHtml(storeName) + '</div>',
      '</div>',
      '<div class="label-process-repair">' + App.escapeHtml(repairTypeName) + '</div>',
      '<div class="label-process-body">',
      '  <div class="label-process-title">' + App.escapeHtml(title) + '</div>',
      '  <div class="label-process-serial"><span class="label-process-serial-lbl">' +
        App.escapeHtml(serialLabel) + ':</span> ' + App.escapeHtml(serialValue) +
        (details ? ' <span class="label-process-details">· ' + App.escapeHtml(details) + '</span>' : '') +
        '</div>',
      '</div>',
    ];

    if (candidate.barcode && window.Code128) {
      try {
        parts.push(
          '<div class="label-barcode label-process-barcode">' +
          window.Code128.renderSvg(candidate.barcode, {
            moduleWidth: 1.2,
            height: 40,
            quietZone: 4,
            fill: true,
          }) +
          '</div>'
        );
      } catch (error) {
        parts.push('<div class="label-meta">' + App.escapeHtml(candidate.barcode) + '</div>');
      }
    }

    return '<div class="label-card label-card-process" style="--label-w:' + size.width_mm + 'mm;--label-h:' +
      size.height_mm + 'mm">' + parts.join('') + '</div>';
  }

  function labelHtml(candidate, size) {
    if (isProcessLabel(candidate)) {
      return processLabelHtml(candidate, size);
    }
    const fields = size.fields || ['model', 'price', 'barcode'];
    const has = function (field) {
      return fields.indexOf(field) !== -1;
    };
    const parts = [];

    const brand = candidate.brand || '';
    const model = candidate.model || candidate.name || '';
    /* El título lleva marca y modelo en la misma línea (p. ej.
       "APPLE iPhone 14 Pro Max") para ganar espacio a la ficha del equipo. */
    if (has('brand') && brand && has('model')) {
      parts.push('<div class="label-title">' + App.escapeHtml((brand + ' ' + model).trim()) + '</div>');
    } else if (has('name') || has('model')) {
      parts.push('<div class="label-title">' + App.escapeHtml(candidate.title) + '</div>');
    }
    // Los datos propios del equipo se muestran siempre en cualquier tamaño.
    // No dependen de json/label_sizes.json para que una configuración vieja
    // (en memoria o en caché del navegador) no los oculte.
    const isDevice = candidate.type === 'device';
    const color = isDevice && candidate.color ? candidate.color : '';
    const memory = isDevice && candidate.memory_gb
      ? candidate.memory_gb + ' GB'
      : '';
    const battery = isDevice &&
      candidate.battery_percent !== null &&
      candidate.battery_percent !== undefined
      ? 'Bat. ' + candidate.battery_percent + '%'
      : '';
    const sim = isDevice && candidate.sim_type
      ? 'SIM ' + (candidate.sim_type === 'digital' ? 'Digital' : 'Física')
      : '';
    /* La condición (por ejemplo "recibido") ya no se imprime: ocupaba una
       fila completa y no aporta al cliente. La SIM va junto a la batería y
       toda la ficha (color, memoria, batería, SIM e IMEI) se imprime grande. */
    const variant = [color, memory, battery, sim].filter(Boolean).join(' · ');
    if (variant) {
      parts.push('<div class="label-variant">' + App.escapeHtml(variant) + '</div>');
    }
    if (candidate.imei) {
      parts.push('<div class="label-imei">' + App.escapeHtml(candidate.serial_label || 'IMEI') +
        ' ' + App.escapeHtml(candidate.imei) + '</div>');
    }
    parts.push('<div class="label-price">' + App.escapeHtml(App.formatMoney(candidate.price)) + '</div>');
    if (candidate.barcode && window.Code128) {
      try {
        parts.push('<div class="label-barcode">' + window.Code128.renderSvg(candidate.barcode, {
          moduleWidth: 1.2,
          height: 40,
          quietZone: 8,
          fill: true,
        }) + '</div>');
      } catch (error) {
        parts.push('<div class="label-meta">' + App.escapeHtml(candidate.barcode) + '</div>');
      }
    }
    return '<div class="label-card" style="--label-w:' + size.width_mm + 'mm;--label-h:' +
      size.height_mm + 'mm">' + parts.join('') + '</div>';
  }

  function renderCandidates() {
    const container = el('label-candidates');
    if (!container) return;
    const kind = el('label-kind').value;
    const kindDesc = kind === 'process'
      ? 'equipos en proceso (taller)'
      : (kind === 'device' ? 'equipos' : kind === 'product' ? 'productos' : 'equipos y productos');
    setText('label-candidates-hint', local.candidates.length + ' resultado(s) para ' + kindDesc + '.');
    if (!local.candidates.length) {
      container.innerHTML = '<p class="empty-state"><strong>Sin resultados</strong>Cambia el tipo o el texto de búsqueda.</p>';
      return;
    }
    container.innerHTML = local.candidates.map(function (candidate) {
      const key = keyOf(candidate);
      const checked = local.selected.has(key) ? ' checked' : '';
      const isDevice = candidate.type === 'device' || candidate.type === 'order';
      const isProcess = isProcessLabel(candidate);
      const detail = isDevice
        ? (candidate.serial_label || 'IMEI') + ' ' + (candidate.imei || candidate.barcode || '') +
          (candidate.color ? ' · ' + candidate.color : '')
        : 'SKU ' + candidate.sku + ' · Stock ' + (candidate.quantity || 0);

      const priceHtml = isProcess
        ? '<span class="candidate-price" style="font-size:12px;color:var(--ink-soft);font-weight:700;">Taller</span>'
        : '<span class="candidate-price">' + App.formatMoney(candidate.price) + '</span>';

      const badgeHtml = isProcess
        ? '<span class="badge" style="background:#111;color:#fff;border:1px solid #000;font-size:10px;font-weight:900;padding:2px 6px;letter-spacing:0.04em;">PROCESO</span>'
        : '<span class="badge ' + (isDevice ? 'badge-info' : 'badge-active') + '">' +
          (isDevice ? 'Equipo' : 'Producto') + '</span>';

      return [
        '<label class="candidate-item' + (isProcess ? ' is-process' : '') + '">',
        '  <input type="checkbox" data-key="' + App.escapeHtml(key) + '"' + checked + '>',
        '  <span class="candidate-body">',
        '    <strong>' + App.escapeHtml(candidate.title) + '</strong>',
        '    <span class="cell-muted">' + App.escapeHtml(detail) + '</span>',
        '  </span>',
        '  ' + priceHtml,
        '  ' + badgeHtml,
        '</label>',
      ].join('');
    }).join('');
  }

  function renderPreview() {
    const container = el('label-preview');
    const items = selectedItems();
    setText('label-selected-count', items.length + (items.length === 1 ? ' seleccionada' : ' seleccionadas'));
    if (!container) return;
    if (!items.length) {
      container.innerHTML = '<p class="empty-state">Selecciona al menos una etiqueta.</p>';
      return;
    }
    container.innerHTML = items.map(function (candidate) {
      const isDevice = candidate.type === 'device' || candidate.type === 'order';
      const isProcess = isProcessLabel(candidate);
      const key = keyOf(candidate);
      let repairSelectHtml = '';
      if (isProcess) {
        const currentRepair = candidate.repair_type_name || 'Cambio de pantalla';
        const opts = (local.repairTypes || []).map(function (rt) {
          const sel = (rt.name.toLowerCase() === currentRepair.toLowerCase()) ? ' selected' : '';
          return '<option value="' + App.escapeHtml(rt.name) + '"' + sel + '>' + App.escapeHtml(rt.name) + '</option>';
        }).join('');
        repairSelectHtml = '<label style="display:inline-flex;align-items:center;gap:4px;font-size:11px;margin:0 8px;">' +
          '<span class="muted">Reparación:</span>' +
          '<select data-repair-select="' + App.escapeHtml(key) + '" style="font-size:11px;padding:1px 6px;border-radius:4px;border:1px solid var(--line);">' +
          opts +
          '</select></label>';
      }
      const toggleBar = isDevice ? (
        '<div class="label-preview-actions" style="margin-bottom:6px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:4px;">' +
        '  <div style="display:flex;align-items:center;">' +
        '    <span class="small muted">' + (isProcess ? 'Diseño: <strong>Reparación / Taller</strong>' : 'Diseño: <strong>Venta</strong>') + '</span>' +
        '    ' + repairSelectHtml +
        '  </div>' +
        '  <button class="btn btn-ghost btn-xs" type="button" data-label-toggle="' + App.escapeHtml(key) + '" style="font-size:11px;padding:2px 8px;">' +
        '    Cambiar a ' + (isProcess ? 'Venta' : 'Reparación') +
        '  </button>' +
        '</div>'
      ) : '';
      return '<div class="label-preview-wrapper" style="margin-bottom:12px;">' +
        toggleBar +
        labelHtml(candidate, local.size) +
        '</div>';
    }).join('');

    // Asignar listeners para cambiar diseño
    container.querySelectorAll('[data-label-toggle]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        const itemKey = btn.getAttribute('data-label-toggle');
        const item = local.selected.get(itemKey);
        if (item) {
          const currentProcess = isProcessLabel(item);
          item.forceMode = currentProcess ? 'sale' : 'process';
          renderPreview();
        }
      });
    });

    // Asignar listeners para cambiar tipo de reparación
    container.querySelectorAll('[data-repair-select]').forEach(function (select) {
      select.addEventListener('change', function () {
        const itemKey = select.getAttribute('data-repair-select');
        const item = local.selected.get(itemKey);
        if (item) {
          item.repair_type_name = select.value;
          renderPreview();
        }
      });
    });
  }

  function applyPrintPage(size) {
    /* El tamaño de papel debe ser el de la etiqueta y sin márgenes: si se
       deja el margen general de 4 mm, la tarjeta de 50 x 30 mm no cabe y el
       navegador la recorta o la escala. */
    let style = el('label-print-page');
    if (!style) {
      style = document.createElement('style');
      style.id = 'label-print-page';
      document.head.appendChild(style);
    }
    style.textContent = '@page { size: ' + size.width_mm + 'mm ' +
      size.height_mm + 'mm; margin: 0; }';
    const area = el('print-area');
    if (area) area.style.setProperty('--print-w', size.width_mm + 'mm');
  }

  function renderPrintArea() {
    const container = el('print-area');
    const items = selectedItems();
    if (!container) return;
    applyPrintPage(local.size);
    const copies = copyCount();
    const labels = [];
    items.forEach(function (candidate) {
      for (let index = 0; index < copies; index += 1) {
        labels.push(labelHtml(candidate, local.size));
      }
    });
    container.innerHTML = labels.join('');
  }

  async function loadConfig() {
    const path = storeId()
      ? '/api/labels/config?store_id=' + encodeURIComponent(storeId())
      : '/api/labels/config';
    const [cfg, types] = await Promise.all([
      App.api(path),
      App.api('/api/repair-types').catch(function () { return []; }),
    ]);
    local.config = cfg;
    local.repairTypes = Array.isArray(types) ? types : (types.items || []);
    renderSizeOptions();
  }

  async function loadCandidates() {
    const params = [storeId() ? 'store_id=' + encodeURIComponent(storeId()) : ''];
    const kind = el('label-kind').value || 'device';
    const search = (el('label-search').value || '').trim();
    const urlParams = new URLSearchParams(window.location.search);
    const deviceParam = urlParams.get('device') || urlParams.get('devices');
    const orderParam = urlParams.get('order');
    if (deviceParam) {
      params.push('device_id=' + encodeURIComponent(deviceParam.split(',')[0].trim()));
    }
    if (orderParam) {
      params.push('order_id=' + encodeURIComponent(orderParam.trim()));
    }
    params.push('kind=' + encodeURIComponent(kind));
    params.push('limit=100');
    if (search) params.push('search=' + encodeURIComponent(search));
    local.candidates = await App.api('/api/labels/candidates?' + params.filter(Boolean).join('&'));

    // Actualiza los objetos seleccionados con los datos frescos.
    local.candidates.forEach(function (candidate) {
      const key = keyOf(candidate);
      if (local.selected.has(key)) local.selected.set(key, candidate);
    });
    renderCandidates();
    renderPreview();
  }

  function selectKey(key, checked) {
    const candidate = local.candidates.find(function (item) {
      return keyOf(item) === key;
    });
    if (!candidate) return;
    if (checked) local.selected.set(key, candidate);
    else local.selected.delete(key);
    renderPreview();
  }

  async function reloadAll() {
    await loadConfig();
    await loadCandidates();
  }

  async function printLabels() {
    const items = selectedItems();
    if (!items.length) {
      await App.fire({
        icon: 'info',
        title: 'Sin etiquetas',
        text: 'Selecciona al menos un equipo o producto.',
      });
      return;
    }
    if (!window.Code128) {
      await App.fire({ icon: 'error', title: 'Falta la librería', text: 'No se cargó el generador Code128.' });
      return;
    }
    const deviceIds = items.filter(function (item) {
      return item.type === 'device';
    }).map(function (item) {
      return item.id;
    });
    const orderIds = items.filter(function (item) {
      return item.type === 'order';
    }).map(function (item) {
      return item.id;
    });
    const productIds = items.filter(function (item) {
      return item.type === 'product';
    }).map(function (item) {
      return item.id;
    });

    App.loading('Preparando etiquetas…');
    try {
      const result = await App.api('/api/labels/print', {
        method: 'POST',
        body: {
          size: local.size.code,
          copies: copyCount(),
          device_ids: deviceIds,
          order_ids: orderIds,
          product_ids: productIds,
        },
      });
      App.closeLoading();
      renderPrintArea();
      window.print();
      App.toast(result.label_count + ' etiqueta(s) enviadas a impresión.');
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  function preselectFromUrl() {
    const params = new URLSearchParams(window.location.search);
    const raw = [];
    const device = params.get('device');
    const devices = params.get('devices');
    const order = params.get('order');
    const product = params.get('product');
    const products = params.get('products');
    if (device) raw.push('device:' + device);
    if (order) raw.push('order:' + order);
    if (devices) devices.split(',').forEach(function (id) {
      if (id.trim()) raw.push('device:' + id.trim());
    });
    if (product) raw.push('product:' + product);
    if (products) products.split(',').forEach(function (id) {
      if (id.trim()) raw.push('product:' + id.trim());
    });
    if (!raw.length) return 0;
    let matched = 0;
    local.candidates.forEach(function (candidate) {
      const key = keyOf(candidate);
      const isMatch = raw.indexOf(key) !== -1 || (order && candidate.order_id && Number(candidate.order_id) === Number(order));
      if (isMatch && !local.selected.has(key)) {
        if (params.get('mode') === 'process') {
          candidate.forceMode = 'process';
        }
        local.selected.set(key, candidate);
        matched += 1;
      }
    });
    if (matched === 0 && (device || order) && local.candidates.length === 1) {
      const cand = local.candidates[0];
      if (params.get('mode') === 'process') {
        cand.forceMode = 'process';
      }
      local.selected.set(keyOf(cand), cand);
      matched = 1;
    }
    return matched;
  }

  function bindEvents() {
    el('btn-labels-refresh').addEventListener('click', function () {
      reloadAll().catch(App.showError);
    });
    el('label-kind').addEventListener('change', function () {
      loadCandidates().catch(App.showError);
    });
    const labelsCamBtn = el('btn-labels-cam');
    if (labelsCamBtn) {
      labelsCamBtn.addEventListener('click', function () {
        App.openCameraScanner(function (code) {
          const input = el('label-search');
          if (input) {
            input.value = code;
            loadCandidates().catch(App.showError);
          }
        }, { title: 'Etiquetas · Buscar por código o IMEI' }).catch(function (err) {
          console.warn('Camera scanner:', err);
        });
      });
    }
    el('label-search').addEventListener('input', App.debounce(function () {
      loadCandidates().catch(App.showError);
    }, 350));
    el('label-size').addEventListener('change', function () {
      local.size = findSize(el('label-size').value);
      setText('label-preview-hint', 'Tamaño ' + local.size.label + ' · Code128.');
      renderPreview();
    });
    el('label-copies').addEventListener('change', function () {
      if (copyCount() !== Number(el('label-copies').value)) {
        el('label-copies').value = copyCount();
      }
    });
    el('btn-select-all').addEventListener('click', function () {
      local.candidates.forEach(function (candidate) {
        local.selected.set(keyOf(candidate), candidate);
      });
      renderCandidates();
      renderPreview();
    });
    el('btn-clear-selection').addEventListener('click', function () {
      local.selected.clear();
      renderCandidates();
      renderPreview();
    });
    el('label-candidates').addEventListener('change', function (event) {
      const input = event.target.closest('input[data-key]');
      if (!input) return;
      selectKey(input.getAttribute('data-key'), input.checked);
    });
    el('btn-print-labels').addEventListener('click', function () {
      printLabels().catch(App.showError);
    });
    window.addEventListener('afterprint', function () {
      el('print-area').innerHTML = '';
    });
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('labels'))) return;

    try {
      const params = new URLSearchParams(window.location.search);
      if (params.get('product') || params.get('products')) {
        el('label-kind').value = 'product';
      } else if (params.get('order') || params.get('mode') === 'process') {
        el('label-kind').value = 'process';
      } else if (params.get('device') || params.get('devices')) {
        el('label-kind').value = 'device';
      }
      await App.initStorePicker('page-store', function () {
        local.selected.clear();
        reloadAll().catch(App.showError);
      });
      bindEvents();
      await reloadAll();
      const matched = preselectFromUrl();
      if (matched) {
        renderCandidates();
        renderPreview();
        if (matched === 1) App.toast('Etiqueta preseleccionada.');
        if (params.get('auto') === '1' || params.get('print') === '1') {
          window.setTimeout(function () {
            printLabels().catch(function (err) {
              console.error('Auto-impresión de etiqueta:', err);
            });
          }, 350);
        }
      } else if (params.get('device') || params.get('devices') || params.get('product') || params.get('order')) {
        App.toast('No se encontró el elemento solicitado en esta tienda.', 'warning');
      }
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
