/* Inventario: stock, dispositivos, movimientos y escaneo */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    stock: [],
    devices: [],
    movements: [],
    categories: [],
    repairTypes: [],
    suppliers: [],
    tab: 'stock',
    generation: 0,
    requests: {},
    loaded: { stock: false, devices: false, movements: false },
    deleted: [],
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

  function withStore(path) {
    if (!storeId()) return path;
    return path + (path.indexOf('?') === -1 ? '?' : '&') + 'store_id=' + encodeURIComponent(storeId());
  }

  function fillCategorySelects() {
    const options = ['<option value="">Todas</option>'].concat(local.categories.map(function (category) {
      return '<option value="' + category.id + '">' + App.escapeHtml(category.name) + '</option>';
    }));
    ['stock-category', 'device-category'].forEach(function (id) {
      const select = el(id);
      if (!select) return;
      const current = select.value;
      select.innerHTML = options.join('');
      if (current) select.value = current;
    });
  }

  function categoryName(id) {
    const category = local.categories.find(function (item) {
      return item.id === Number(id);
    });
    return category ? category.name : '—';
  }

  function moneyOrDash(value) {
    return value === undefined || value === null ? '—' : App.formatMoney(value);
  }

  function renderSummary(summary) {
    const pendingCosts = Number(summary.cost_pending_devices || 0);
    setText('tab-btn-costs', 'Costos pendientes' + (pendingCosts ? ' (' + pendingCosts + ')' : ''));
    setText('stat-stock-units', String(summary.stock_units || 0));
    setText('stat-stock-products', String(summary.product_count || 0));
    setText('stat-low-stock', String(summary.low_stock_products || 0));
    setText('stat-devices', String(summary.devices_total || 0));
    setText('stat-devices-hint', (summary.devices_in_stock || 0) + ' en stock');
  }

  function renderStock() {
    const tbody = el('stock-tbody');
    if (!tbody) return;
    setText('stock-count', local.stock.length + ' registros');
    if (!local.stock.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="empty-state"><strong>Sin existencias</strong>Ajusta los filtros o registra una entrada.</td></tr>';
      return;
    }
    tbody.innerHTML = local.stock.map(function (row) {
      const badgeClass = row.out_of_stock ? 'badge-danger' : (row.low_stock ? 'badge-warning' : 'badge-active');
      const admin = App.isAdmin();
      return [
        '<tr>',
        '<td data-label="Producto"><strong>' + App.escapeHtml(row.product_name) + '</strong>' +
          (row.brand ? '<br><span class="cell-muted">' + App.escapeHtml(row.brand) + '</span>' : '') + '</td>',
        '<td data-label="Categoría">' + App.escapeHtml(row.category_name) + '</td>',
        '<td data-label="SKU / Código"><span class="mono">' + App.escapeHtml(row.sku) + '</span>' +
          '<br><span class="cell-muted mono">' + App.escapeHtml(row.barcode) + '</span></td>',
        '<td data-label="Cantidad" class="text-right"><span class="badge ' + badgeClass + '">' + row.quantity + '</span></td>',
        '<td data-label="Mínimo" class="text-right">' + row.min_quantity + '</td>',
        '<td data-label="Precio" class="text-right">' + App.formatMoney(row.suggested_price) + '</td>',
        '<td data-label="Tienda">' + App.escapeHtml(row.store_name) + '</td>',
        '<td data-label="Acciones"><div class="table-actions">' +
          (admin ? '<button class="btn btn-ghost btn-sm" type="button" data-action="adjust" data-id="' + row.id + '">Ajustar</button>' +
            '<button class="btn btn-ghost btn-sm" type="button" data-action="min" data-id="' + row.id + '">Mínimo</button>' : '') +
          '<a class="btn btn-ghost btn-sm" href="/etiquetas?product=' + row.catalog_product_id + '">Etiqueta</a>' +
        '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  function renderDevices() {
    const tbody = el('devices-tbody');
    if (!tbody) return;
    setText('devices-count', local.devices.length + ' equipos');
    if (!local.devices.length) {
      tbody.innerHTML = '<tr><td colspan="9" class="empty-state"><strong>Sin dispositivos</strong>Registra un equipo o compra uno usado.</td></tr>';
      return;
    }
    tbody.innerHTML = local.devices.map(function (device) {
      const badge = device.status === 'en_stock' ? 'badge-active' : (device.status === 'vendido' ? 'badge-inactive' : 'badge-warning');
      const admin = App.isAdmin();
      return [
        '<tr>',
        '<td data-label="Equipo"><strong>' + App.escapeHtml(device.brand + ' ' + device.model) + '</strong>' +
          '<br><span class="cell-muted">' + App.escapeHtml([device.color, device.memory_gb ? device.memory_gb + ' GB' : ''].filter(Boolean).join(' · ') || '—') + '</span></td>',
        '<td data-label="' + App.escapeHtml(window.DeviceCatalog.serialLabel(device.imei)) + '"><span class="mono">' + App.escapeHtml(device.imei) + '</span></td>',
        '<td data-label="Categoría">' + App.escapeHtml(device.category_name || '—') + '</td>',
        '<td data-label="Estado"><span class="badge ' + badge + '">' + App.escapeHtml(App.deviceStatusLabel(device.status)) + '</span>' +
          (device.repair_pending ? ' <span class="badge badge-warning">Rep. pendiente</span>' : '') +
          (device.cost_pending && admin ? ' <span class="badge badge-warning">Costo pendiente</span>' : '') +
          (device.warnings && device.warnings.length
            ? ' <span class="badge badge-warning" title="' + App.escapeHtml('Avisos: ' + warningsLabel(device.warnings)) + '">Avisos: ' + App.escapeHtml(warningsLabel(device.warnings)) + '</span>'
            : '') + '</td>',
        '<td data-label="Condición">' + App.escapeHtml(App.conditionLabel(device.condition)) + '</td>',
        '<td data-label="Compra" class="text-right">' + moneyOrDash(device.purchase_price) + '</td>',
        '<td data-label="Venta" class="text-right">' + App.formatMoney(device.sale_price) + '</td>',
        '<td data-label="Tienda">' + App.escapeHtml(device.store_name || '—') + '</td>',
        '<td data-label="Acciones"><div class="table-actions">' +
          (admin ? '<button class="btn btn-ghost btn-sm" type="button" data-action="edit" data-id="' + device.id + '">Editar</button>' : '') +
          '<button class="btn btn-ghost btn-sm" type="button" data-action="history" data-id="' + device.id + '">Historial</button>' +
          '<a class="btn btn-ghost btn-sm" href="/etiquetas?device=' + device.id + '">Etiqueta</a>' +
          (canDeleteDevices() && device.status === 'en_stock'
            ? '<button class="btn btn-danger btn-sm" type="button" data-action="delete" data-id="' + device.id + '">Borrar</button>'
            : '') +
        '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  function renderCosts() {
    const tbody = el('costs-tbody');
    setText('costs-count', local.costs.length + (local.costs.length === 1 ? ' equipo' : ' equipos'));
    if (!local.costs.length) {
      tbody.innerHTML = '<tr><td colspan="4" class="empty-state"><strong>Todo al día</strong>Ningún equipo tiene pendiente el costo de compra.</td></tr>';
      return;
    }
    tbody.innerHTML = local.costs.map(function (device) {
      return [
        '<tr>',
        '<td data-label="Equipo"><strong>' + App.escapeHtml(device.brand + ' ' + device.model) + '</strong>' +
          '<br><span class="cell-muted mono">' + App.escapeHtml(device.imei) + '</span></td>',
        '<td data-label="Ingresó">' + App.escapeHtml(App.formatDateTime(device.created_at)) + '</td>',
        '<td data-label="Estado">' + App.escapeHtml(App.deviceStatusLabel(device.status)) +
          '<br><span class="cell-muted">' + App.escapeHtml(device.store_name || '—') + '</span></td>',
        '<td data-label="Acciones"><div class="table-actions"><button class="btn btn-primary btn-sm" type="button" data-id="' + device.id + '">Agregar costo</button></div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function addCost(device) {
    const result = await App.formFire({
      title: 'Agregar costo de compra',
      html: '<p class="small muted">' + App.escapeHtml(device.brand + ' ' + device.model + ' · ' + device.imei) + '</p>' +
        (device.skip_expense ? '<p class="small">Este equipo se montó sin gasto: no se descuenta del plante.</p>' : ''),
      input: 'number',
      inputAttributes: { min: '0', step: 'any', inputmode: 'decimal', 'aria-label': 'Costo de compra' },
      inputPlaceholder: 'Costo de compra',
      showCancelButton: true,
      confirmButtonText: 'Guardar costo',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      inputValidator: function (value) {
        return Number(value) > 0 ? undefined : 'Escribe un costo mayor a cero.';
      },
    }, function (value) {
      return App.api('/api/inventory/devices/' + device.id + '/cost', { method: 'PUT', body: { purchase_price: Number(value) } });
    });
    if (!result.isConfirmed) return;
    try {
      App.toast('Costo guardado.');
    } catch (error) {
      await App.showError(error);
    }
    await Promise.all([refreshTab('costs'), refreshTab('devices'), loadSummary(), loadPosition(), loadCapital(true)]);
  }

  function canDeleteDevices() {
    return !!(App.state.user && App.state.user.can_delete_devices);
  }

  function renderDeleted() {
    const tbody = el('deleted-tbody');
    setText('deleted-count', local.deleted.length + (local.deleted.length === 1 ? ' equipo' : ' equipos'));
    if (!local.deleted.length) {
      tbody.innerHTML = '<tr><td colspan="5" class="empty-state"><strong>Sin equipos borrados</strong>Aquí queda el motivo de cada equipo que se borre.</td></tr>';
      return;
    }
    tbody.innerHTML = local.deleted.map(function (device) {
      return [
        '<tr>',
        '<td data-label="Equipo"><strong>' + App.escapeHtml(device.brand + ' ' + device.model) + '</strong>' +
          '<br><span class="cell-muted mono">' + App.escapeHtml(device.imei) + '</span></td>',
        '<td data-label="Borrado">' + App.escapeHtml(App.formatDateTime(device.deleted_at)) +
          '<br><span class="cell-muted">' + App.escapeHtml([device.deleted_by_name, device.store_name].filter(Boolean).join(' · ')) + '</span></td>',
        '<td data-label="Qué pasó">' + (device.kind === 'equipo_perdido' ? 'El equipo ya no está' : 'Error de registro') + '</td>',
        '<td data-label="Motivo">' + App.escapeHtml(device.reason) + '</td>',
        '<td data-label="Compra" class="text-right">' + moneyOrDash(device.purchase_price) + '</td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function deleteDevice(device) {
    const result = await App.formFire({
      icon: 'warning',
      title: '¿Borrar este equipo?',
      html: [
        '<p><strong>' + App.escapeHtml(device.brand + ' ' + device.model) + '</strong><br>',
        '<span class="small muted">' + App.escapeHtml(device.imei + ' · ' + (device.store_name || '')) + '</span></p>',
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label for="delete-kind">¿Qué pasó? <span class="required">*</span></label>',
        '    <select id="delete-kind">',
        '      <option value="">Selecciona una opción</option>',
        '      <option value="error_registro">Se registró por error</option>',
        '      <option value="equipo_perdido">El equipo ya no está (robo, pérdida o daño)</option>',
        '    </select>',
        '    <span class="form-hint" id="delete-kind-hint">Según lo que escojas cambia el plante.</span>',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="delete-reason">Motivo detallado <span class="required">*</span></label>',
        '    <textarea id="delete-reason" rows="4" maxlength="1000" placeholder="Explica qué pasó con el equipo y por qué hay que borrarlo"></textarea>',
        '    <span class="form-hint">Queda guardado con tu nombre, la fecha y la hora.</span>',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Borrar equipo',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        el('delete-kind').addEventListener('change', function () {
          const hints = {
            error_registro: 'Si su costo se había descontado del plante al ingresarlo, vuelve al plante. Las compras de usados no cambian.',
            equipo_perdido: 'Su costo sigue descontado del plante, porque esa plata sí se gastó.',
          };
          setText('delete-kind-hint', hints[this.value] || 'Según lo que escojas cambia el plante.');
        });
      },
      preConfirm: function () {
        const kind = el('delete-kind').value;
        const reason = el('delete-reason').value.trim().replace(/\s+/g, ' ');
        if (!kind) {
          window.Swal.showValidationMessage('Selecciona qué pasó con el equipo.');
          return false;
        }
        if (reason.length < 20 || reason.split(' ').length < 4) {
          window.Swal.showValidationMessage('Explica el motivo con más detalle (mínimo 4 palabras y 20 letras).');
          return false;
        }
        return { kind: kind, reason: reason };
      },
    }, function (value) {
      return App.api('/api/inventory/devices/' + device.id + '/delete', { method: 'POST', body: value });
    });
    if (!result.isConfirmed) return;
    try {
      App.toast('Equipo borrado.');
    } catch (error) {
      await App.showError(error);
    }
    await Promise.all([
      refreshTab('devices'), refreshTab('costs'), refreshTab('deleted'),
      loadSummary(), loadPosition(), loadCapital(true),
    ]);
  }

  function renderMovements() {
    const tbody = el('movements-tbody');
    if (!tbody) return;
    setText('movements-count', local.movements.length + ' movimientos');
    if (!local.movements.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-state"><strong>Sin movimientos</strong>Los ajustes de inventario aparecerán aquí.</td></tr>';
      return;
    }
    tbody.innerHTML = local.movements.map(function (movement) {
      const positive = Number(movement.quantity) > 0;
      return [
        '<tr>',
        '<td data-label="Fecha">' + App.escapeHtml(App.formatDateTime(movement.created_at)) + '</td>',
        '<td data-label="Producto"><strong>' + App.escapeHtml(movement.product_name) + '</strong><br><span class="cell-muted mono">' + App.escapeHtml(movement.sku) + '</span></td>',
        '<td data-label="Tipo">' + App.escapeHtml(App.movementLabel(movement.movement_type)) + '</td>',
        '<td data-label="Cantidad" class="text-right"><span class="mono ' + (positive ? 'text-success' : 'text-danger') + '">' +
          (positive ? '+' : '') + movement.quantity + '</span></td>',
        '<td data-label="Motivo">' + App.escapeHtml(movement.reason || '—') + '</td>',
        '<td data-label="Usuario">' + App.escapeHtml(movement.user_name || '—') + '</td>',
        '<td data-label="Tienda">' + App.escapeHtml(movement.store_name) + '</td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function loadSummary() {
    const generation = local.generation;
    try {
      const summary = await App.api(withStore('/api/inventory/summary'));
      if (generation === local.generation) renderSummary(summary);
    } catch (error) {
      if (generation !== local.generation || error.status === 403) return;
      throw error;
    }
  }

  async function loadPosition() {
    const panel = el('inventory-position');
    if (!panel || !App.isAdmin()) return;
    const generation = local.generation;
    try {
      const data = await App.api(withStore('/api/inventory/position?include_capital=0'));
      if (generation !== local.generation) return;
      const phones = data.phones || {};
      const debts = data.debts || {};
      setText('pos-phones-cost', moneyOrDash(phones.cost));
      setText('pos-phones-hint', (phones.units || 0) + ' teléfono(s) en stock a costo de compra');
      setText('pos-phones-paid-cost', moneyOrDash(phones.paid_cost));
      setText('pos-phones-paid-hint', 'Solo teléfonos · ' + (phones.paid_units || 0) + ' sin deuda');
      setText('pos-phones-debt-cost', moneyOrDash(phones.debt_cost));
      setText(
        'pos-phones-debt-hint',
        (phones.debt_units || 0) + ' con deuda' +
          (phones.undefined_units ? ' · ' + phones.undefined_units + ' sin definir' : '')
      );
      setText('pos-phones-owed', moneyOrDash(phones.debt_owed));
      setText('pos-debts-balance', moneyOrDash(debts.balance));
      setText(
        'pos-debts-hint',
        (debts.active_count || 0) + ' activas · ' + (debts.overdue_count || 0) + ' vencidas'
      );
      panel.hidden = false;
    } catch (error) {
      if (generation !== local.generation || error.status === 403) return;
      throw error;
    }
  }

  /* ------------------------------------------------------------------ plante */
  const CAPITAL_TYPES = {
    equipos: {
      title: 'Plante de equipos',
      subtitle: 'Teléfonos, portátiles, tablets y relojes: ventas cobradas y arreglos. Los obsequios restan de este plante.',
      salesLabel: 'Ventas de equipos',
      salesHint: 'Equipos vendidos desde el plante fijado',
      giftLabel: 'Obsequios descontados',
      giftHint: 'Accesorios regalados al vender un equipo',
      repairs: true,
    },
    accesorios: {
      title: 'Plante de accesorios',
      subtitle: 'Todo lo que no es equipo serializado. El valor de los obsequios se traspasa desde el plante de equipos.',
      salesLabel: 'Ventas de accesorios',
      salesHint: 'Accesorios vendidos desde el plante fijado',
      giftLabel: 'Obsequios sumados',
      giftHint: 'Valor recibido del plante de equipos',
      repairs: false,
    },
  };

  const MOVEMENT_LABELS = { ingreso: 'Ingreso', egreso: 'Egreso', ajuste: 'Ajuste' };

  const capital = { type: 'equipos', positions: {}, movements: {} };

  function capitalParams(path) {
    const params = ['capital_type=' + capital.type];
    if (storeId()) params.push('store_id=' + storeId());
    return path + (path.indexOf('?') === -1 ? '?' : '&') + params.join('&');
  }

  function renderCapital(data) {
    const panel = el('capital-panel');
    if (!panel) return;
    const isEquipos = capital.type === 'equipos';

    setText('capital-title', isEquipos ? 'Plante de equipos' : 'Plante de accesorios');
    const subtitle = el('capital-subtitle');
    if (subtitle) {
      subtitle.textContent = isEquipos
        ? 'Costo de compra en stock, capital adicional del administrador y deducciones (usados, garantías y compras).'
        : 'Costo de compra en stock, capital adicional del administrador y deducciones de accesorios.';
    }

    const warning = el('capital-warning');
    if (warning) {
      let text = '';
      if (data.partial) {
        text = data.stores_without_plante + ' de ' + data.stores + ' tienda(s) todavía sin capital adicional fijado.';
      }
      warning.textContent = text;
      warning.hidden = !text;
    }

    setText('cap-stock-cost', App.formatMoney(data.inventory_cost || 0));
    setText('cap-stock-hint', isEquipos ? 'Equipos en stock sin deuda' : 'Suma en stock (stock × costo)');
    setText('cap-admin-extra', App.formatMoney(data.admin_capital || 0));
    setText(
      'cap-admin-hint',
      data.fixed_at
        ? (data.fixed_by || '—') + ' · Base: ' + App.formatMoney(data.base_amount || data.base || 0)
        : 'Sin capital adicional fijado'
    );
    setText('cap-total-plante', App.formatMoney(data.total_plante || 0));
    setText('cap-total-hint', 'Costo en stock + Capital adicional');

    const salesTotal = Number(data.sales_total || (data.movements && data.movements.sales) || 0);
    setText('cap-sales-label', isEquipos ? 'Ventas de equipos' : 'Ventas de accesorios');
    setText('cap-sales-val', '+' + App.formatMoney(salesTotal));
    setText('cap-sales-hint', isEquipos ? 'Suma al capital adicional' : 'Accesorios vendidos en caja');

    if (isEquipos) {
      setText('cap-deduction-1-label', 'Compras de usados');
      setText('cap-deduction-1-val', '−' + App.formatMoney(data.used_purchases || 0));
      setText('cap-deduction-1-hint', 'Total pagado en compras de usados');

      setText('cap-deduction-2-label', 'Arreglos y garantías');
      setText('cap-deduction-2-val', '−' + App.formatMoney(data.warranty_costs || 0));
      setText('cap-deduction-2-hint', 'Arreglos pagados con el plante');

      setText('cap-deduction-3-label', 'Dispositivos ingresados');
      setText('cap-deduction-3-val', '−' + App.formatMoney(data.direct_device_purchases || 0));
      setText('cap-deduction-3-hint', 'Costo de equipos ingresados a inventario');
      if (el('cap-deduction-3-card')) el('cap-deduction-3-card').hidden = false;
    } else {
      setText('cap-deduction-1-label', 'Compras ingresadas');
      setText('cap-deduction-1-val', '−' + App.formatMoney(data.accessory_purchases || 0));
      setText('cap-deduction-1-hint', 'Costo total de accesorios ingresados');

      setText('cap-deduction-2-label', 'Ganancia de obsequios');
      setText('cap-deduction-2-val', '+' + App.formatMoney(data.gift_earnings || data.pending_gift_reimbursement || 0));
      setText('cap-deduction-2-hint', 'Cobrado al teléfono como venta de accesorio');

      setText('cap-deduction-3-label', 'Reembolso obsequios');
      setText('cap-deduction-3-val', '−' + App.formatMoney(data.pending_gift_reimbursement || 0));
      setText('cap-deduction-3-hint', 'Pendiente por transferir al plante');
      if (el('cap-deduction-3-card')) el('cap-deduction-3-card').hidden = false;
    }

    const ded2Val = el('cap-deduction-2-val');
    if (ded2Val) {
      ded2Val.classList.toggle('text-danger', isEquipos);
      ded2Val.classList.toggle('text-success', !isEquipos);
    }
    const ded3Val = el('cap-deduction-3-val');
    if (ded3Val) {
      ded3Val.classList.toggle('text-danger', true);
      ded3Val.classList.toggle('text-success', false);
    }

    const personalTotal = Number(data.personal_expenses || (data.movements && data.movements.personal) || 0);
    setText('cap-personal-val', '−' + App.formatMoney(personalTotal));
    setText('cap-personal-hint', isEquipos ? 'Deducción al plante de equipos' : 'Deducción al plante de accesorios');

    if (el('cap-current')) {
      setText('cap-current', App.formatMoney(data.admin_capital || 0));
    }

    panel.hidden = false;
  }

  function renderCapitalMovements(rows) {
    const wrap = el('capital-movements-wrap');
    const body = el('capital-movements');
    if (!wrap || !body) return;
    if (!rows.length) {
      wrap.hidden = true;
      body.innerHTML = '';
      return;
    }
    const canDelete = App.isAdmin();
    body.innerHTML = rows.map(function (row) {
      return (
        '<tr>' +
        '<td data-label="Fecha">' + App.escapeHtml(App.formatDateTime(row.created_at)) + '</td>' +
        '<td data-label="Tienda">' + App.escapeHtml(row.store_name || '—') + '</td>' +
        '<td data-label="Tipo">' + (MOVEMENT_LABELS[row.movement_type] || row.movement_type) + '</td>' +
        '<td data-label="Valor" class="text-right ' + (row.signed_amount < 0 ? 'text-danger' : '') + '">' +
          App.formatMoney(row.signed_amount) + '</td>' +
        '<td data-label="Concepto">' + App.escapeHtml(row.concept || '—') + '</td>' +
        '<td data-label="Registró">' + App.escapeHtml(row.user_name || '—') + '</td>' +
        '<td data-label="Acciones" class="text-right">' +
          (canDelete
            ? '<button class="btn btn-ghost btn-sm" type="button" data-action="del-movement" data-id="' +
              row.id + '">Eliminar</button>'
            : '') +
        '</td>' +
        '</tr>'
      );
    }).join('');
    wrap.hidden = false;
  }

  async function loadCapital(force) {
    if (!App.isAdmin()) return;
    const type = capital.type;
    const generation = local.generation;
    if (force || !capital.positions[type]) {
      capital.positions[type] = App.api(capitalParams('/api/capital/position'));
    }
    if (!capital.movements[type]) {
      capital.movements[type] = App.api(capitalParams('/api/capital/movements'));
    }
    const position = capital.positions[type];
    const movementList = capital.movements[type];
    try {
      const [data, movements] = await Promise.all([position, movementList]);
      if (generation !== local.generation || type !== capital.type || position !== capital.positions[type]) return;
      renderCapital(data);
      renderCapitalMovements(movements);
    } catch (error) {
      if (generation !== local.generation) return;
      if (capital.positions[type] === position) delete capital.positions[type];
      if (capital.movements[type] === movementList) delete capital.movements[type];
      if (type !== capital.type || error.status === 403) return;
      throw error;
    }
  }

  function refreshCapital() {
    delete capital.positions[capital.type];
    delete capital.movements[capital.type];
    return loadCapital();
  }

  function requireStoreForCapital() {
    if (storeId()) return true;
    App.fire({ icon: 'info', title: 'Selecciona una tienda', text: 'El plante se maneja por tienda.' });
    return false;
  }

  async function fixCapitalBase() {
    if (!requireStoreForCapital()) return;
    const current = capital.positions[capital.type] ? await capital.positions[capital.type] : null;
    const currentVal = current && (current.admin_capital !== null && current.admin_capital !== undefined ? current.admin_capital : current.base);
    const result = await App.formFire({
      title: 'Capital adicional de ' + capital.type,
      html:
        '<div class="form-group">' +
          '<label for="cap-fix-amount">Monto de capital / efectivo adicional del admin</label>' +
          '<input type="number" id="cap-fix-amount" min="0" step="1" inputmode="numeric" value="' +
            (currentVal !== null && currentVal !== undefined ? Math.round(currentVal) : '') + '">' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="cap-fix-notes">Notas</label>' +
          '<input type="text" id="cap-fix-notes" maxlength="500" placeholder="Opcional">' +
        '</div>' +
        '<p class="form-hint">Este valor se suma al costo del inventario en stock para conformar el Total Plante.</p>',
      showCancelButton: true,
      confirmButtonText: 'Guardar capital',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const input = document.getElementById('cap-fix-amount');
        const value = Number(input && input.value);
        if (!input || input.value === '' || !isFinite(value) || value < 0) {
          window.Swal.showValidationMessage('Indica un monto válido.');
          return false;
        }
        return {
          base_amount: value,
          notes: (document.getElementById('cap-fix-notes').value || '').trim(),
        };
      },
    }, function (value) {
      return App.api('/api/capital/base', {
        method: 'POST',
        body: {
          store_id: storeId(),
          capital_type: capital.type,
          base_amount: value.base_amount,
          notes: value.notes || null,
        },
      });
    });
    if (!result || !result.isConfirmed) return;
    try {
      App.toast('Capital adicional guardado.');
      await refreshCapital();
    } catch (error) {
      await App.showError(error);
    }
  }

  async function capitalMovement(type) {
    if (!requireStoreForCapital()) return;
    const isIngreso = type === 'ingreso';
    const result = await App.formFire({
      title: isIngreso ? 'Agregar efectivo al plante' : 'Quitar efectivo del plante',
      html:
        '<div class="form-group">' +
          '<label for="cap-mv-amount">Valor</label>' +
          '<input type="number" id="cap-mv-amount" min="1" step="1" inputmode="numeric">' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="cap-mv-concept">Concepto</label>' +
          '<input type="text" id="cap-mv-concept" maxlength="200" placeholder="' +
            (isIngreso ? 'Efectivo que queda en el caja' : 'Retiro o gasto del plante') + '">' +
        '</div>' +
        '<p class="form-hint">' +
          (isIngreso
            ? 'Suma al plante de ' + capital.type + '. No mueve la caja: es un ajuste de capital.'
            : 'Resta del plante de ' + capital.type + '. No mueve la caja: es un ajuste de capital.') +
        '</p>',
      showCancelButton: true,
      confirmButtonText: isIngreso ? 'Agregar' : 'Quitar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const amount = Number(document.getElementById('cap-mv-amount').value);
        const concept = (document.getElementById('cap-mv-concept').value || '').trim();
        if (!isFinite(amount) || amount <= 0) {
          window.Swal.showValidationMessage('Indica un valor mayor que cero.');
          return false;
        }
        if (!concept) {
          window.Swal.showValidationMessage('Escribe el concepto.');
          return false;
        }
        return { amount: amount, concept: concept };
      },
    }, function (value) {
      return App.api('/api/capital/movements', {
        method: 'POST',
        body: {
          store_id: storeId(),
          capital_type: capital.type,
          movement_type: type,
          amount: value.amount,
          concept: value.concept,
        },
      });
    });
    if (!result || !result.isConfirmed) return;
    try {
      App.toast('Movimiento registrado.');
      await refreshCapital();
    } catch (error) {
      await App.showError(error);
    }
  }

  async function deleteCapitalMovement(id) {
    const confirmed = await App.confirm({
      title: '¿Eliminar este ajuste del plante?',
      text: 'El valor deja de contar en el plante de ' + capital.type + '.',
      confirmText: 'Sí, eliminar',
    });
    if (!confirmed) return;
    try {
      await App.api('/api/capital/movements/' + id, { method: 'DELETE' });
      App.toast('Ajuste eliminado.');
      await refreshCapital();
    } catch (error) {
      await App.showError(error);
    }
  }

  function switchCapitalType(type) {
    if (type === capital.type) return;
    capital.type = type;
    document.querySelectorAll('[data-capital-type]').forEach(function (button) {
      const active = button.getAttribute('data-capital-type') === type;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    loadCapital().catch(App.showError);
    if (personal.request) renderPersonal();
  }

  // ---------------------------------------------------------------------------
  // Gastos personales (solo usuarios habilitados)
  // ---------------------------------------------------------------------------
  const personal = { rows: [], request: null };

  function todayDate() {
    const d = new Date();
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return y + '-' + m + '-' + day;
  }

  function canPersonalExpenses() {
    return App.isAdmin() || !!(App.state.user && App.state.user.can_personal_expenses);
  }

  function renderPersonal() {
    const panel = el('personal-panel');
    const body = el('personal-tbody');
    if (!panel || !body) return;
    if (!canPersonalExpenses()) {
      panel.hidden = true;
      return;
    }
    panel.hidden = false;
    const rows = personal.rows.filter(function (row) {
      return row.capital_type === capital.type;
    });
    body.innerHTML = rows.length
      ? rows.map(function (row) {
        const isDeuda = row.expense_type === 'deuda';
        const typeBadge = isDeuda
          ? '<span class="badge badge-warning">Deuda</span>'
          : '<span class="badge badge-neutral">Gasto</span>';

        let statusBadge = '<span class="badge badge-success">Pagado</span>';
        if (isDeuda) {
          if (row.balance <= 0 || row.status === 'pagada') {
            statusBadge = '<span class="badge badge-success">Pagada</span>';
          } else if (row.paid_amount > 0 || row.status === 'parcial') {
            statusBadge = '<span class="badge badge-warning">Parcial</span>';
          } else {
            statusBadge = '<span class="badge badge-danger">Pendiente</span>';
          }
        }

        const desc = '<strong>' + App.escapeHtml(row.description) + '</strong>' +
          (row.creditor_name ? '<br><small class="text-muted">Acreedor: ' + App.escapeHtml(row.creditor_name) + '</small>' : '') +
          (row.due_date ? '<br><small class="text-muted">Vence: ' + App.escapeHtml(row.due_date) + '</small>' : '') +
          (row.user_name ? '<br><small class="text-muted">Por: ' + App.escapeHtml(row.user_name) + '</small>' : '');

        const actions = [];
        if (isDeuda && (row.balance || 0) > 0) {
          actions.push('<button class="btn btn-primary btn-xs" type="button" data-action="pay-personal" data-id="' + row.id + '">+ Abonar</button>');
        }
        if (isDeuda && (row.paid_amount || 0) > 0) {
          actions.push('<button class="btn btn-ghost btn-xs" type="button" data-action="view-personal-payments" data-id="' + row.id + '">Abonos</button>');
        }
        actions.push('<button class="btn btn-ghost btn-xs text-danger" type="button" data-action="del-personal" data-id="' + row.id + '">Eliminar</button>');

        return (
          '<tr>' +
          '<td data-label="Fecha" class="cell-nowrap">' + App.escapeHtml(row.expense_date || '—') + '</td>' +
          '<td data-label="Tipo">' + typeBadge + '</td>' +
          '<td data-label="Descripción / Acreedor">' + desc + '</td>' +
          '<td data-label="Observación">' + App.escapeHtml(row.observation || '—') + '</td>' +
          '<td data-label="Total" class="text-right">' + App.formatMoney(row.amount) + '</td>' +
          '<td data-label="Abonado" class="text-right' + (isDeuda && row.paid_amount > 0 ? ' text-success' : '') + '">' +
            App.formatMoney(isDeuda ? (row.paid_amount || 0) : row.amount) + '</td>' +
          '<td data-label="Saldo" class="text-right' + (isDeuda && row.balance > 0 ? ' text-danger' : '') + '">' +
            App.formatMoney(isDeuda ? (row.balance || 0) : 0) + '</td>' +
          '<td data-label="Estado">' + statusBadge + '</td>' +
          '<td data-label="Plante">' + (row.affects_plante ? '<span class="badge badge-danger">Resta</span>' : '<span class="badge badge-neutral">No afecta</span>') + '</td>' +
          '<td data-label="Acciones" class="text-right">' + actions.join(' ') + '</td>' +
          '</tr>'
        );
      }).join('')
      : '<tr><td colspan="10" class="empty-state"><strong>Sin gastos ni deudas del negocio</strong>Registra gastos o deudas del negocio cuando los necesites.</td></tr>';
    panel.hidden = false;
    applyPersonalCollapsed(rows);
  }

  // Lista de gastos del negocio plegable: el estado se recuerda en este navegador.
  const PERSONAL_COLLAPSED_KEY = 'monster.personalListCollapsed';

  function isPersonalCollapsed() {
    try { return localStorage.getItem(PERSONAL_COLLAPSED_KEY) === '1'; } catch (_) { return false; }
  }

  function setPersonalCollapsed(collapsed) {
    try { localStorage.setItem(PERSONAL_COLLAPSED_KEY, collapsed ? '1' : '0'); } catch (_) { /* sin almacenamiento */ }
    applyPersonalCollapsed();
  }

  function applyPersonalCollapsed(rows) {
    const list = el('personal-list');
    const toggle = el('btn-personal-toggle');
    const summary = el('personal-collapsed-summary');
    if (!list || !toggle) return;
    const visibleRows = rows || personal.rows.filter(function (row) {
      return row.capital_type === capital.type;
    });
    const collapsed = isPersonalCollapsed();
    const count = visibleRows.length;
    list.hidden = collapsed;
    toggle.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
    toggle.textContent = collapsed ? 'Mostrar lista (' + count + ')' : 'Ocultar lista';
    if (summary) {
      if (collapsed) {
        const pending = visibleRows.filter(function (row) {
          return row.expense_type === 'deuda' && (row.balance || 0) > 0;
        });
        const pendingTotal = pending.reduce(function (sum, row) { return sum + (row.balance || 0); }, 0);
        summary.textContent = count + (count === 1 ? ' registro oculto' : ' registros ocultos') +
          (pending.length
            ? ' · ' + pending.length + (pending.length === 1 ? ' deuda pendiente' : ' deudas pendientes') + ' por ' + App.formatMoney(pendingTotal)
            : ' · sin deudas pendientes');
      }
      summary.hidden = !collapsed;
    }
  }

  async function loadPersonal(force) {
    if (!canPersonalExpenses()) return;
    if (force || !personal.request) {
      personal.request = App.api(withStore('/api/capital/personal-expenses'));
    }
    const request = personal.request;
    try {
      const rows = await request;
      if (personal.request !== request) return;
      personal.rows = rows;
      renderPersonal();
    } catch (error) {
      if (personal.request !== request) return;
      personal.request = null;
      if (error.status === 403) {
        el('personal-panel').hidden = true;
        return;
      }
      throw error;
    }
  }

  async function addPersonalExpense() {
    if (!canPersonalExpenses()) {
      App.toast('No tienes permisos para registrar gastos del negocio.', 'warning');
      return;
    }
    if (!requireStoreForCapital()) return;
    const result = await App.formFire({
      title: 'Registrar gasto del negocio',
      html:
        '<div class="form-grid">' +
          '<div class="form-group span-2">' +
            '<label for="per-description">Descripción / Concepto <span class="required">*</span></label>' +
            '<input type="text" id="per-description" maxlength="200" placeholder="Ej.: salida de dinero para aseo, tintas, transporte">' +
          '</div>' +
          '<div class="form-group span-2">' +
            '<label for="per-observation">Observación</label>' +
            '<textarea id="per-observation" maxlength="1000" placeholder="Detalles u observaciones del gasto"></textarea>' +
          '</div>' +
          '<div class="form-group">' +
            '<label for="per-amount">Valor <span class="required">*</span></label>' +
            '<input type="number" id="per-amount" min="1" step="1" inputmode="numeric">' +
          '</div>' +
          '<div class="form-group">' +
            '<label for="per-date">Fecha</label>' +
            '<input type="date" id="per-date">' +
          '</div>' +
          '<div class="form-group span-2">' +
            '<label class="checkbox-row"><input type="checkbox" id="per-affects" checked><span>Descuenta del plante de ' + capital.type + '</span></label>' +
          '</div>' +
        '</div>',
      width: 640,
      showCancelButton: true,
      confirmButtonText: 'Registrar gasto',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const date = el('per-date');
        if (date) date.value = todayDate();
      },
      preConfirm: function () {
        const description = (el('per-description').value || '').trim();
        const amount = Number(el('per-amount').value || 0);
        if (description.length < 3) {
          window.Swal.showValidationMessage('Escribe la descripción del gasto.');
          return false;
        }
        if (!isFinite(amount) || amount <= 0) {
          window.Swal.showValidationMessage('El valor debe ser mayor que cero.');
          return false;
        }
        return {
          expense_type: 'gasto',
          description: description,
          observation: (el('per-observation').value || '').trim(),
          amount: amount,
          expense_date: (el('per-date').value || '').trim() || null,
          affects_plante: el('per-affects').checked,
        };
      },
    }, function (value) {
      return App.api('/api/capital/personal-expenses', {
        method: 'POST',
        body: Object.assign({ store_id: storeId(), capital_type: capital.type }, value),
      });
    });
    if (!result || !result.isConfirmed) return;
    try {
      App.toast('Gasto del negocio registrado.');
      personal.rows = [];
      await Promise.all([loadPersonal(true), loadCapital(true)]);
    } catch (error) {
      await App.showError(error);
    }
  }

  async function addBusinessDebt() {
    if (!canPersonalExpenses()) {
      App.toast('No tienes permisos para registrar deudas del negocio.', 'warning');
      return;
    }
    if (!requireStoreForCapital()) return;
    const result = await App.formFire({
      title: 'Registrar deuda del negocio',
      html:
        '<div class="form-grid">' +
          '<div class="form-group span-2">' +
            '<label for="debt-description">Concepto de la deuda <span class="required">*</span></label>' +
            '<input type="text" id="debt-description" maxlength="200" placeholder="Ej.: Arriendo del local, Adecuación de vitrinas">' +
          '</div>' +
          '<div class="form-group">' +
            '<label for="debt-creditor">Acreedor / A quién se le debe</label>' +
            '<input type="text" id="debt-creditor" maxlength="150" placeholder="Ej.: Don Hernán, Ferretería">' +
          '</div>' +
          '<div class="form-group">' +
            '<label for="debt-amount">Monto total de la deuda <span class="required">*</span></label>' +
            '<input type="number" id="debt-amount" min="1" step="1" inputmode="numeric">' +
          '</div>' +
          '<div class="form-group">' +
            '<label for="debt-initial">Abono inicial (opcional)</label>' +
            '<input type="number" id="debt-initial" min="0" step="1" inputmode="numeric" value="0">' +
          '</div>' +
          '<div class="form-group">' +
            '<label for="debt-method">Método abono inicial</label>' +
            '<select id="debt-method">' +
              '<option value="efectivo">Efectivo</option>' +
              '<option value="transferencia">Transferencia</option>' +
              '<option value="otro">Otro</option>' +
            '</select>' +
          '</div>' +
          '<div class="form-group">' +
            '<label for="debt-date">Fecha de registro</label>' +
            '<input type="date" id="debt-date">' +
          '</div>' +
          '<div class="form-group">' +
            '<label for="debt-due">Fecha límite de pago (opcional)</label>' +
            '<input type="date" id="debt-due">' +
          '</div>' +
          '<div class="form-group span-2">' +
            '<label for="debt-obs">Observación / Notas</label>' +
            '<textarea id="debt-obs" maxlength="1000" placeholder="Condiciones de pago u otros acuerdos"></textarea>' +
          '</div>' +
          '<div class="form-group span-2">' +
            '<label class="checkbox-row"><input type="checkbox" id="debt-affects" checked><span>Los abonos descuentan del plante de ' + capital.type + '</span></label>' +
          '</div>' +
        '</div>',
      width: 640,
      showCancelButton: true,
      confirmButtonText: 'Registrar deuda',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const date = el('debt-date');
        if (date) date.value = todayDate();
      },
      preConfirm: function () {
        const description = (el('debt-description').value || '').trim();
        const amount = Number(el('debt-amount').value || 0);
        const initial = Number(el('debt-initial').value || 0);
        if (description.length < 3) {
          window.Swal.showValidationMessage('Escribe el concepto de la deuda.');
          return false;
        }
        if (!isFinite(amount) || amount <= 0) {
          window.Swal.showValidationMessage('El monto total debe ser mayor que cero.');
          return false;
        }
        if (initial < 0 || initial > amount) {
          window.Swal.showValidationMessage('El abono inicial no puede ser negativo ni superar el total de la deuda.');
          return false;
        }
        return {
          expense_type: 'deuda',
          description: description,
          creditor_name: (el('debt-creditor').value || '').trim() || null,
          amount: amount,
          initial_payment: initial,
          payment_method: el('debt-method').value,
          due_date: (el('debt-due').value || '').trim() || null,
          observation: (el('debt-obs').value || '').trim(),
          expense_date: (el('debt-date').value || '').trim() || null,
          affects_plante: el('debt-affects').checked,
        };
      },
    }, function (value) {
      return App.api('/api/capital/personal-expenses', {
        method: 'POST',
        body: Object.assign({ store_id: storeId(), capital_type: capital.type }, value),
      });
    });
    if (!result || !result.isConfirmed) return;
    try {
      App.toast('Deuda del negocio registrada.');
      personal.rows = [];
      await Promise.all([loadPersonal(true), loadCapital(true)]);
    } catch (error) {
      await App.showError(error);
    }
  }

  async function payBusinessDebt(id) {
    const row = personal.rows.find(function (r) { return r.id === id; });
    if (!row) return;
    const balance = Number(row.balance || 0);
    if (balance <= 0) {
      App.toast('Esta deuda ya está saldada.');
      return;
    }

    const result = await App.formFire({
      title: 'Abonar a deuda del negocio',
      html:
        '<div class="mb-3 text-left" style="background:var(--bg-subtle, #f8f9fa);padding:1rem;border-radius:8px;font-size:0.95rem;">' +
          '<p class="mb-1"><strong>Deuda:</strong> ' + App.escapeHtml(row.description) + '</p>' +
          (row.creditor_name ? '<p class="mb-1"><strong>Acreedor:</strong> ' + App.escapeHtml(row.creditor_name) + '</p>' : '') +
          '<p class="mb-1"><strong>Total:</strong> ' + App.formatMoney(row.amount) + ' · <strong>Abonado:</strong> ' + App.formatMoney(row.paid_amount || 0) + '</p>' +
          '<p class="text-danger mb-0"><strong>Saldo restante:</strong> ' + App.formatMoney(balance) + '</p>' +
        '</div>' +
        '<div class="form-grid">' +
          '<div class="form-group">' +
            '<label for="pay-amount">Monto del abono <span class="required">*</span></label>' +
            '<input type="number" id="pay-amount" min="1" max="' + balance + '" step="1" inputmode="numeric" value="' + balance + '">' +
          '</div>' +
          '<div class="form-group">' +
            '<label for="pay-method">Método de pago</label>' +
            '<select id="pay-method">' +
              '<option value="efectivo">Efectivo</option>' +
              '<option value="transferencia">Transferencia</option>' +
              '<option value="tarjeta">Tarjeta</option>' +
              '<option value="otro">Otro</option>' +
            '</select>' +
          '</div>' +
          '<div class="form-group span-2">' +
            '<label for="pay-date">Fecha del abono</label>' +
            '<input type="date" id="pay-date">' +
          '</div>' +
          '<div class="form-group span-2">' +
            '<label for="pay-notes">Notas / Comprobante</label>' +
            '<textarea id="pay-notes" maxlength="1000" placeholder="Número de comprobante o detalle del abono"></textarea>' +
          '</div>' +
        '</div>',
      width: 540,
      showCancelButton: true,
      confirmButtonText: 'Registrar abono',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const date = el('pay-date');
        if (date) date.value = todayDate();
      },
      preConfirm: function () {
        const amount = Number(el('pay-amount').value || 0);
        if (!isFinite(amount) || amount <= 0) {
          window.Swal.showValidationMessage('El monto debe ser mayor que cero.');
          return false;
        }
        if (amount > balance) {
          window.Swal.showValidationMessage('El abono no puede superar el saldo pendiente de ' + App.formatMoney(balance) + '.');
          return false;
        }
        return {
          amount: amount,
          payment_method: el('pay-method').value,
          payment_date: (el('pay-date').value || '').trim() || null,
          notes: (el('pay-notes').value || '').trim(),
        };
      },
    }, function (value) {
      return App.api('/api/capital/personal-expenses/' + id + '/payments', {
        method: 'POST',
        body: value,
      });
    });
    if (!result || !result.isConfirmed) return;
    try {
      App.toast('Abono registrado con éxito.');
      personal.rows = [];
      await Promise.all([loadPersonal(true), loadCapital(true)]);
    } catch (error) {
      await App.showError(error);
    }
  }

  async function viewDebtPayments(id) {
    const row = personal.rows.find(function (r) { return r.id === id; });
    try {
      const payments = await App.api('/api/capital/personal-expenses/' + id + '/payments');
      const canDel = App.isAdmin();
      const rowsHtml = payments.length
        ? payments.map(function (p) {
          return (
            '<tr>' +
            '<td>' + App.escapeHtml(p.payment_date || '—') + '</td>' +
            '<td class="text-right"><strong>' + App.formatMoney(p.amount) + '</strong></td>' +
            '<td>' + App.escapeHtml(p.payment_method || 'efectivo') + '</td>' +
            '<td>' + App.escapeHtml(p.user_name || '—') + '</td>' +
            '<td>' + App.escapeHtml(p.notes || '—') + '</td>' +
            (canDel
              ? '<td class="text-right"><button class="btn btn-ghost btn-xs text-danger" type="button" data-del-pay="' + p.id + '">Eliminar</button></td>'
              : '') +
            '</tr>'
          );
        }).join('')
        : '<tr><td colspan="6" class="empty-state">No hay abonos registrados para esta deuda.</td></tr>';

      const title = row ? 'Abonos: ' + App.escapeHtml(row.description) : 'Historial de abonos';
      await App.fire({
        title: title,
        html:
          '<div class="table-wrap is-cards mt-2">' +
            '<table>' +
              '<thead>' +
                '<tr>' +
                  '<th>Fecha</th>' +
                  '<th class="text-right">Monto</th>' +
                  '<th>Método</th>' +
                  '<th>Registró</th>' +
                  '<th>Notas</th>' +
                  (canDel ? '<th class="text-right"></th>' : '') +
                '</tr>' +
              '</thead>' +
              '<tbody>' + rowsHtml + '</tbody>' +
            '</table>' +
          '</div>',
        width: 700,
        showConfirmButton: true,
        confirmButtonText: 'Cerrar',
        didOpen: function (modal) {
          if (!canDel) return;
          modal.addEventListener('click', async function (ev) {
            const btn = ev.target.closest('button[data-del-pay]');
            if (!btn) return;
            const payId = Number(btn.getAttribute('data-del-pay'));
            const ok = await App.confirm({
              title: '¿Eliminar este abono?',
              text: 'Se revertirá el monto en el saldo de la deuda.',
              confirmText: 'Sí, eliminar',
            });
            if (!ok) return;
            try {
              await App.api('/api/capital/personal-expenses/' + id + '/payments/' + payId, { method: 'DELETE' });
              App.toast('Abono eliminado.');
              window.Swal.close();
              personal.rows = [];
              await Promise.all([loadPersonal(true), loadCapital(true)]);
            } catch (err) {
              await App.showError(err);
            }
          });
        },
      });
    } catch (err) {
      await App.showError(err);
    }
  }

  async function deletePersonalExpense(id) {
    const row = personal.rows.find(function (r) { return r.id === id; });
    const isDeuda = row && row.expense_type === 'deuda';
    const confirmed = await App.confirm({
      title: isDeuda ? '¿Eliminar esta deuda del negocio?' : '¿Eliminar este gasto del negocio?',
      text: 'Deja de contar en el plante si estaba marcado.',
      confirmText: 'Sí, eliminar',
    });
    if (!confirmed) return;
    try {
      await App.api('/api/capital/personal-expenses/' + id, { method: 'DELETE' });
      App.toast(isDeuda ? 'Deuda eliminada.' : 'Gasto eliminado.');
      personal.rows = [];
      await Promise.all([loadPersonal(true), loadCapital(true)]);
    } catch (error) {
      await App.showError(error);
    }
  }

  async function loadRows(name, path, render) {
    const request = App.api(path);
    local.requests[name] = request;
    try {
      const rows = await request;
      if (local.requests[name] !== request) return;
      local[name] = rows;
      local.loaded[name] = true;
      render();
    } catch (error) {
      if (local.requests[name] === request) throw error;
    } finally {
      if (local.requests[name] === request) delete local.requests[name];
    }
  }

  function loadStock() {
    const params = [storeId() ? 'store_id=' + storeId() : ''];
    const search = (el('stock-search').value || '').trim();
    const category = el('stock-category').value;
    if (search) params.push('search=' + encodeURIComponent(search));
    if (category) params.push('category_id=' + encodeURIComponent(category));
    if (el('stock-low').checked) params.push('low_stock=1');
    if (!el('stock-zero').checked) params.push('include_zero=0');
    return loadRows('stock', '/api/inventory/stock?' + params.filter(Boolean).join('&'), renderStock);
  }

  function loadDevices() {
    const params = [storeId() ? 'store_id=' + storeId() : ''];
    const search = (el('device-search').value || '').trim();
    if (search) params.push('search=' + encodeURIComponent(search));
    if (el('device-status').value) params.push('status=' + encodeURIComponent(el('device-status').value));
    if (el('device-category').value) params.push('category_id=' + encodeURIComponent(el('device-category').value));
    return loadRows('devices', '/api/inventory/devices?' + params.filter(Boolean).join('&'), renderDevices);
  }

  function loadMovements() {
    return loadRows('movements', withStore('/api/inventory/movements?limit=100'), renderMovements);
  }

  function loadCosts() {
    return loadRows('costs', withStore('/api/inventory/devices?cost_pending=1&limit=500'), renderCosts);
  }

  function loadDeleted() {
    return loadRows('deleted', withStore('/api/inventory/devices/deleted'), renderDeleted);
  }

  const tabLoaders = {
    stock: loadStock, devices: loadDevices, costs: loadCosts, movements: loadMovements, deleted: loadDeleted,
  };

  function refreshTab(name) {
    local.loaded[name] = false;
    delete local.requests[name];
    if (name === local.tab) return tabLoaders[name]();
  }

  /* Aviso cuando el superadministrador permitió montar inventario sin gasto. */
  async function loadFreeInventory() {
    const id = storeId();
    local.freeInventory = false;
    el('free-inventory-notice').hidden = true;
    if (!id) return;
    const store = await App.api('/api/stores/' + id);
    if (id !== storeId()) return;
    local.freeInventory = !!store.inventory_without_expense;
    el('free-inventory-notice').hidden = !local.freeInventory;
  }

  async function loadAll() {
    const generation = ++local.generation;
    capital.positions = {};
    capital.movements = {};
    personal.rows = [];
    personal.request = null;
    local.requests = {};
    Object.keys(tabLoaders).forEach(function (name) {
      local[name] = [];
      local.loaded[name] = false;
      const table = el(name + '-tbody');
      table.innerHTML = '<tr><td colspan="8" class="empty-state">Cargando…</td></tr>';
    });
    ['capital-panel', 'personal-panel', 'inventory-position'].forEach(function (id) {
      el(id).hidden = true;
    });
    try {
      await Promise.all([loadSummary(), loadFreeInventory(), tabLoaders[local.tab]()]);
    } finally {
      if (generation === local.generation) {
        [loadPosition(), loadCapital(), loadPersonal()].forEach(function (request) {
          request.catch(App.showError);
        });
      }
    }
  }

  async function switchTab(name) {
    local.tab = name;
    document.querySelectorAll('.tab[data-tab]').forEach(function (button) {
      const active = button.getAttribute('data-tab') === name;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    ['stock', 'devices', 'costs', 'movements', 'deleted'].forEach(function (tab) {
      const panel = el('tab-' + tab);
      if (panel) panel.hidden = tab !== name;
    });
    try {
      if (!local.loaded[name] && !local.requests[name]) await tabLoaders[name]();
    } catch (error) {
      await App.showError(error);
    }
  }

  function showScanResult(payload) {
    const container = el('scan-result');
    if (!container) return;
    const isDevice = payload.scan_type === 'device';
    const title = isDevice
      ? payload.brand + ' ' + payload.model
      : payload.name;
    const rows = [];
    if (isDevice) {
      rows.push([window.DeviceCatalog.serialLabel(payload.imei), payload.imei]);
      rows.push(['Estado', App.deviceStatusLabel(payload.status)]);
      rows.push(['Condición', App.conditionLabel(payload.condition)]);
      rows.push(['Reparación', payload.repair_pending ? 'Pendiente' : 'Al día']);
      if (payload.warnings && payload.warnings.length) rows.push(['Avisos', warningsLabel(payload.warnings)]);
      rows.push(['Tienda', payload.store_name || '—']);
      rows.push(['Precio', App.formatMoney(payload.sale_price)]);
      if (payload.processor) rows.push(['Procesador', payload.processor]);
      if (payload.ram_gb) rows.push(['RAM', payload.ram_gb + ' GB']);
      if (payload.storage_gb) rows.push(['Almacenamiento', payload.storage_gb + ' GB']);
      if (payload.screen_inches) rows.push(['Pantalla', payload.screen_inches + ' pulgadas']);
      if (payload.serial_number) rows.push(['Serial del fabricante', payload.serial_number]);
    } else {
      rows.push(['SKU', payload.sku]);
      rows.push(['Código', payload.barcode]);
      rows.push(['Stock', payload.stock ? payload.stock.quantity + ' unidades' : '—']);
      rows.push(['Precio', App.formatMoney(payload.suggested_price)]);
    }

    container.hidden = false;
    container.innerHTML = [
      '<div class="scan-result-head">',
      '  <div>',
      '    <span class="badge ' + (isDevice ? 'badge-info' : 'badge-active') + '">' + (isDevice ? 'Dispositivo' : 'Producto') + '</span>',
      '    <h3>' + App.escapeHtml(title) + '</h3>',
      '  </div>',
      '  <button class="btn btn-ghost btn-sm" type="button" id="btn-close-scan">Cerrar</button>',
      '</div>',
      '<dl class="kv">' + rows.map(function (row) {
        return '<dt>' + row[0] + '</dt><dd>' + App.escapeHtml(row[1]) + '</dd>';
      }).join('') + '</dl>',
      '<div class="table-actions mt-2">',
      isDevice
        ? '<button class="btn btn-ghost btn-sm" type="button" id="btn-scan-history">Ver historial</button>' +
          '<a class="btn btn-ghost btn-sm" href="/etiquetas?device=' + payload.id + '">Imprimir etiqueta</a>'
        : (App.isAdmin()
          ? '<button class="btn btn-ghost btn-sm" type="button" id="btn-scan-adjust">Ajustar stock</button>'
          : '') +
          '<a class="btn btn-ghost btn-sm" href="/etiquetas?product=' + payload.id + '">Imprimir etiqueta</a>',
      '</div>',
    ].join('');

    el('btn-close-scan').addEventListener('click', function () {
      container.hidden = true;
      container.innerHTML = '';
      App.focusScanner('#scan-input');
    });
    if (isDevice) {
      el('btn-scan-history').addEventListener('click', function () {
        showHistory(payload.id);
      });
    } else if (el('btn-scan-adjust')) {
      el('btn-scan-adjust').addEventListener('click', function () {
        const row = local.stock.find(function (item) {
          return item.catalog_product_id === payload.id;
        });
        if (!row) {
          App.fire({ icon: 'info', title: 'Sin registro de stock', text: 'Selecciona la tienda correspondiente e intenta de nuevo.' });
          return;
        }
        adjustForm(row);
      });
    }
  }

  async function scan(rawCode) {
    const code = String(rawCode || '').trim();
    if (!code) return;
    const body = { code: code };
    if (storeId()) body.store_id = storeId();
    try {
      const payload = await App.api('/api/inventory/scan', { method: 'POST', body: body });
      showScanResult(payload);
    } catch (error) {
      if (error.status === 404) {
        App.fire({
          icon: 'warning',
          title: 'Código no encontrado',
          text: 'No hay un dispositivo o producto con el código ' + code + ' en la tienda seleccionada.',
        });
      } else {
        await App.showError(error);
      }
    }
  }

  // Teléfonos primero: es la categoría con la que abre «Nuevo dispositivo».
  function serializedCategories() {
    const isPhone = function (category) {
      return window.DeviceCatalog.kindOfCategory(category.name) === 'phone';
    };
    return local.categories.filter(function (category) {
      return category.is_active && category.control_type === 'serializado';
    }).sort(function (a, b) {
      return isPhone(b) - isPhone(a);
    });
  }

  function categoryById(id) {
    return local.categories.find(function (category) {
      return category.id === Number(id);
    }) || null;
  }

  function categoryAllowsGeneratedCode(select) {
    const category = categoryById(select && select.value);
    return window.DeviceCatalog.allowsGeneratedSerial(category ? category.name : '');
  }

  function syncImeiMode() {
    const categorySelect = el('dev-category');
    if (!categorySelect) return;
    const category = categoryById(categorySelect.value);
    const optional = window.DeviceCatalog.allowsGeneratedSerial(category ? category.name : '');
    const required = el('dev-imei-required');
    const hint = el('dev-imei-hint');
    if (required) required.hidden = optional;
    if (hint) {
      hint.textContent = optional
        ? 'Opcional: si lo dejas vacío se generará un código ' +
          window.DeviceCatalog.generatedPrefix(category ? category.name : '') + '-000001.'
        : 'Obligatorio: 15 dígitos y dígito de control Luhn.';
    }
  }

  // Avisos que muestra el sistema del teléfono (piezas no originales o fallas).
  const DEVICE_WARNINGS = [
    ['camara', 'Aviso de cámara'],
    ['pantalla', 'Aviso de pantalla'],
    ['bateria', 'Aviso de batería'],
    ['face_id', 'Aviso de Face ID'],
  ];

  function warningsLabel(list) {
    return (list || []).map(function (code) {
      const found = DEVICE_WARNINGS.find(function (item) { return item[0] === code; });
      return found ? found[1].replace('Aviso de ', '') : code;
    }).join(', ');
  }

  function warningsFieldHtml() {
    return [
      '  <div class="form-group span-2 device-warnings" id="dev-warnings-group" hidden>',
      '    <label class="checkbox-row"><input type="checkbox" id="dev-has-warnings"><span>El teléfono tiene avisos</span></label>',
      '    <div class="device-warnings-list" id="dev-warnings-list" hidden>',
      DEVICE_WARNINGS.map(function (item) {
        return '      <label class="checkbox-row"><input type="checkbox" name="dev-warning" value="' + item[0] + '"><span>' + item[1] + '</span></label>';
      }).join(''),
      '    </div>',
      '    <span class="form-hint">Márcalo si en Ajustes del teléfono aparecen avisos de piezas o fallas. Se verán en Telegram con /buscar.</span>',
      '  </div>',
    ].join('');
  }

  function syncWarningsList() {
    const toggle = el('dev-has-warnings');
    const list = el('dev-warnings-list');
    if (!toggle || !list) return;
    list.hidden = !toggle.checked;
  }

  function setWarnings(list) {
    const chosen = Array.isArray(list) ? list : [];
    document.querySelectorAll('input[name="dev-warning"]').forEach(function (input) {
      input.checked = chosen.indexOf(input.value) !== -1;
    });
    if (el('dev-has-warnings')) el('dev-has-warnings').checked = chosen.length > 0;
    syncWarningsList();
  }

  function readWarnings() {
    const group = el('dev-warnings-group');
    if (!group || group.hidden || !el('dev-has-warnings') || !el('dev-has-warnings').checked) return [];
    return Array.prototype.slice.call(document.querySelectorAll('input[name="dev-warning"]:checked'))
      .map(function (input) { return input.value; });
  }

  function syncSimMode() {
    const group = el('dev-sim-group');
    if (!group) return;
    const category = categoryById(el('dev-category') && el('dev-category').value);
    const isPhone = window.DeviceCatalog.kindOfCategory(category ? category.name : '') === 'phone';
    group.hidden = !isPhone;
    if (!isPhone && el('dev-sim')) el('dev-sim').value = '';
    const warningsGroup = el('dev-warnings-group');
    if (warningsGroup) {
      warningsGroup.hidden = !isPhone;
      if (!isPhone) setWarnings([]);
    }
  }

  async function loadSuppliersList() {
    if (local.suppliers && local.suppliers.length > 0) {
      return local.suppliers;
    }
    try {
      const results = await Promise.all([
        App.api(withStore('/api/debts/by-supplier?all=1')).catch(function () { return []; }),
        App.api('/api/people?is_supplier=1&limit=500').catch(function () { return []; }),
      ]);
      const bySup = results[0] || [];
      const people = results[1] || [];
      const map = new Map();

      people.forEach(function (p) {
        map.set(Number(p.id), {
          id: p.id,
          creditor_person_id: p.id,
          name: p.full_name || (p.first_name + ' ' + (p.last_name || '')).trim(),
          doc: p.document_number ? ((p.document_type || 'NIT') + ' ' + p.document_number) : '',
          phone: p.phone || '',
        });
      });

      bySup.forEach(function (s) {
        const id = Number(s.creditor_person_id || s.id);
        if (id && map.has(id)) {
          const item = map.get(id);
          if (s.creditor_name) item.name = s.creditor_name;
          if (s.document_number && !item.doc) {
            item.doc = (s.document_type || 'NIT') + ' ' + s.document_number;
          }
        } else if (id) {
          map.set(id, {
            id: id,
            creditor_person_id: id,
            name: s.creditor_name || s.full_name || ('Proveedor #' + id),
            doc: s.document_number ? ((s.document_type || 'NIT') + ' ' + s.document_number) : '',
            phone: s.phone || '',
          });
        } else if (s.creditor_name) {
          const key = 'legacy:' + s.creditor_name.toLowerCase().trim();
          if (!map.has(key)) {
            map.set(key, {
              id: null,
              creditor_person_id: null,
              is_legacy: true,
              legacy_name: s.creditor_name,
              name: s.creditor_name,
              doc: '',
              phone: '',
            });
          }
        }
      });

      local.suppliers = Array.from(map.values()).sort(function (a, b) {
        return (a.name || '').localeCompare(b.name || '');
      });
      return local.suppliers;
    } catch (err) {
      console.warn('Error cargando lista de proveedores:', err);
      return [];
    }
  }

  function populateSupplierSelect(selectEl, selectedId) {
    if (!selectEl) return;
    const currentVal = selectedId !== undefined ? String(selectedId) : selectEl.value;
    const list = local.suppliers || [];
    const saved = list.filter(function (s) { return !s.is_legacy && s.creditor_person_id; });
    const legacy = list.filter(function (s) { return s.is_legacy; });

    const html = ['<option value="">Selecciona un proveedor guardado…</option>'];

    if (saved.length > 0) {
      html.push('<optgroup label="Proveedores guardados">');
      saved.forEach(function (s) {
        const docPart = s.doc ? ' (' + s.doc + ')' : '';
        html.push('<option value="' + s.creditor_person_id + '">' + App.escapeHtml(s.name + docPart) + '</option>');
      });
      html.push('</optgroup>');
    }

    if (legacy.length > 0) {
      html.push('<optgroup label="Acreedores anteriores">');
      legacy.forEach(function (s) {
        html.push('<option value="name:' + App.escapeHtml(s.name) + '">' + App.escapeHtml(s.name) + '</option>');
      });
      html.push('</optgroup>');
    }

    html.push('<optgroup label="Opciones">');
    html.push('<option value="__new__">+ Registrar nuevo proveedor…</option>');
    html.push('</optgroup>');

    selectEl.innerHTML = html.join('');
    if (currentVal) selectEl.value = currentVal;
  }

  function syncDebtPendingMode() {
    const toggle = el('dev-debt-pending');
    const purchase = el('dev-purchase');
    if (!toggle || !purchase) return;
    if (toggle.checked) {
      // El costo de compra se define después en el módulo Deudas: se deja
      // en 1 como marcador. El precio de venta sigue siendo editable.
      if (purchase.dataset.forced === undefined) {
        purchase.dataset.forced = purchase.value || '';
      }
      purchase.value = 1;
      purchase.disabled = true;
    } else {
      purchase.disabled = false;
      if (purchase.dataset.forced !== undefined) {
        purchase.value = purchase.dataset.forced;
        delete purchase.dataset.forced;
      }
    }
  }

  /* El costo se agrega después, en la pestaña Costos pendientes. */
  function syncCostPending() {
    const toggle = el('dev-cost-pending');
    const purchase = el('dev-purchase');
    if (!toggle || !purchase) return;
    if (toggle.checked) purchase.value = '';
    else if (purchase.value === '') purchase.value = 0;
    purchase.disabled = toggle.checked;
  }

  async function lookupInventoryImei(raw) {
    const value = String(raw || '').trim();
    const note = el('dev-imei-note');
    if (!note) return;
    note.hidden = true;
    note.textContent = '';
    note.classList.remove('text-danger', 'text-success');
    if (!/^\d{15}$/.test(value) && !window.DeviceCatalog.isGeneratedSerial(value)) return;
    try {
      const result = await App.api('/api/inventory/devices/lookup?imei=' + encodeURIComponent(value));
      const device = result && result.found ? result.device : null;
      if (!device || !el('dev-imei-note')) return;
      const label = result.serial_label || window.DeviceCatalog.serialLabel(value);
      if (!result.reactivable) {
        note.hidden = false;
        note.classList.add('text-danger');
        note.textContent = 'Este ' + label.toLowerCase() + ' ya está registrado (' +
          App.deviceStatusLabel(device.status) + '). No se puede volver a ingresar.';
        return;
      }
      note.hidden = false;
      note.classList.add('text-success');
      note.textContent = 'Equipo encontrado: se reactivará al guardar. Revisa los datos traídos.';
      window.DeviceCatalog.apply(catalogFields(), device);
      if (el('dev-battery')) el('dev-battery').value = device.battery_percent == null ? '' : device.battery_percent;
      if (el('dev-condition') && device.condition) el('dev-condition').value = device.condition;
      if (el('dev-sale') && device.sale_price != null) el('dev-sale').value = device.sale_price;
      if (el('dev-sim') && device.sim_type) el('dev-sim').value = device.sim_type;
      setWarnings(device.warnings);
      syncImeiMode();
      syncSimMode();
    } catch (error) {
      if (error.status !== 401 && error.status !== 403) {
        note.hidden = false;
        note.textContent = 'No se pudo consultar el equipo. Puedes continuar manualmente.';
      }
    }
  }

  function catalogFields() {
    return {
      category: el('dev-category'),
      brand: el('dev-brand'),
      brandOther: el('dev-brand-other'),
      model: el('dev-model'),
      modelOther: el('dev-model-other'),
      color: el('dev-color'),
      colorOther: el('dev-color-other'),
      memory: el('dev-memory'),
    };
  }

  const laptopCatalog = { tried: false };

  function deviceFormKind() {
    const select = el('dev-category');
    if (!select) return null;
    const option = select.options[select.selectedIndex];
    return window.DeviceCatalog.kindOfCategory(option ? option.textContent : '');
  }

  /* Las marcas y modelos de portátiles se editan desde el sistema. */
  async function ensureLaptopCatalog() {
    if (laptopCatalog.tried) return;
    laptopCatalog.tried = true;
    try {
      const payload = await App.api('/api/device-catalog/options?kind=laptop');
      window.DeviceCatalog.setDynamicCatalog('laptop', payload);
      const select = el('dev-category');
      if (select && deviceFormKind() === 'laptop') {
        select.dispatchEvent(new window.Event('change'));
        syncSpecsMode();
      }
    } catch (error) {
      /* Sin catálogo: la marca y el modelo se pueden escribir a mano. */
    }
  }

  function syncSpecsMode() {
    const group = el('dev-specs');
    if (!group) return;
    const isLaptop = deviceFormKind() === 'laptop';
    group.hidden = !isLaptop;
    if (isLaptop) ensureLaptopCatalog();
  }

  function specValue(id) {
    const node = el(id);
    return node ? String(node.value || '').trim() : '';
  }

  function readSpecs() {
    return {
      serial_number: specValue('dev-serial-number') || null,
      processor: specValue('dev-processor') || null,
      ram_gb: specValue('dev-ram') ? Number(specValue('dev-ram')) : null,
      storage_gb: specValue('dev-storage') ? Number(specValue('dev-storage')) : null,
      screen_inches: specValue('dev-screen') ? Number(specValue('dev-screen')) : null,
    };
  }

  function fillSpecs(device) {
    const map = {
      'dev-serial-number': device.serial_number,
      'dev-processor': device.processor,
      'dev-ram': device.ram_gb,
      'dev-storage': device.storage_gb,
      'dev-screen': device.screen_inches,
    };
    Object.keys(map).forEach(function (id) {
      const node = el(id);
      if (node) node.value = map[id] == null ? '' : map[id];
    });
  }

  /* Solo el superadministrador: el costo no se descuenta del plante. */
  function skipExpenseField(id, checked) {
    if (local.freeInventory) {
      return '<p class="form-hint span-2">Esta tienda tiene permitido montar inventario sin gasto: no se descuenta del plante.</p>';
    }
    if (!App.isSuper()) return '';
    return [
      '  <div class="form-group span-2">',
      '    <label class="checkbox-row"><input type="checkbox" id="' + id + '"' + (checked ? ' checked' : '') + '><span>No registrar como gasto</span></label>',
      '    <span class="form-hint">Entra al inventario con su costo, pero no se descuenta del plante de la tienda.</span>',
      '  </div>',
    ].join('');
  }

  function deviceForm(existing, skipExpense) {
    const isEdit = !!existing && typeof existing === 'object' && existing.id;
    if (!isEdit && !storeId()) {
      App.fire({
        icon: 'info',
        title: 'Selecciona una tienda',
        text: 'Para registrar un dispositivo necesitas elegir la tienda de trabajo.',
      });
      return;
    }
    const catalog = serializedCategories();
    const options = catalog.map(function (category) {
      return '<option value="' + category.id + '">' + App.escapeHtml(category.name) + '</option>';
    });
    if (isEdit && !catalog.some(function (category) {
      return Number(category.id) === Number(existing.category_id);
    })) {
      options.push(
        '<option value="' + existing.category_id + '">' +
        App.escapeHtml(existing.category_name || 'Categoría inactiva') + '</option>'
      );
    }
    if (!options.length) {
      App.fire({ icon: 'info', title: 'Sin categorías serializadas', text: 'Crea una categoría serializada en el catálogo.' });
      return;
    }

    const repairList = (local.repairTypes && local.repairTypes.length) ? local.repairTypes : [
      { id: 4, name: 'Cambio de pantalla' },
      { id: 3, name: 'Cambio de batería' },
      { id: 5, name: 'Cambio de coca trasera' },
      { id: 2, name: 'Cambio de flex' },
    ];
    const repairOptsHtml = repairList.map(function (rt) {
      const isSel = (existing && (Number(existing.repair_type_id) === Number(rt.id) || existing.repair_type_name === rt.name)) ? ' selected' : '';
      return '<option value="' + rt.id + '"' + isSel + '>' + App.escapeHtml(rt.name) + '</option>';
    }).join('');

    // Si el equipo falla y se reintenta, no se registra dos veces al proveedor.
    let createdSupplier = null;

    App.formFire({
      title: isEdit ? 'Editar dispositivo' : (skipExpense ? 'Montar inventario sin gasto' : 'Nuevo dispositivo'),
      width: 720,
      html: [
        '<div class="form-grid dev-form">',
        '  <div class="span-2 dev-form-section">Datos del equipo</div>',
        '  <div class="form-group">',
        '    <label for="dev-category">Categoría <span class="required">*</span></label>',
        '    <select id="dev-category">' + options.join('') + '</select>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="dev-imei">IMEI / Código' + (isEdit ? '' : ' <span class="required" id="dev-imei-required">*</span>') + '</label>',
        isEdit
          ? '    <input type="text" id="dev-imei" inputmode="text" maxlength="15" readonly>'
          : [
            '    <div class="input-with-cam">',
            '      <input type="text" id="dev-imei" inputmode="text" maxlength="15" placeholder="15 dígitos o código TAB-/REL-/LAP-">',
            '      <button class="btn-cam-trigger" id="btn-dev-imei-cam" type="button" aria-label="Escanear IMEI con cámara" title="Escanear IMEI con cámara">',
            '        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h4l2-3h4l2 3h4a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/><circle cx="12" cy="13" r="4"/></svg>',
            '      </button>',
            '    </div>'
          ].join(''),
        '    <span class="form-hint" id="dev-imei-hint">' + (isEdit
          ? 'El IMEI no se puede modificar después de registrar el equipo.'
          : 'Obligatorio: 15 dígitos y dígito de control Luhn.') + '</span>',
        '    <span class="form-hint" id="dev-imei-note" hidden></span>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="dev-brand">Marca <span class="required">*</span></label>',
        '    <select id="dev-brand"></select>',
        '    <input type="text" id="dev-brand-other" maxlength="80" placeholder="Escribe la marca" hidden>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="dev-model">Modelo <span class="required">*</span></label>',
        '    <select id="dev-model"></select>',
        '    <input type="text" id="dev-model-other" maxlength="120" placeholder="Escribe el modelo" hidden>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="dev-color">Color</label>',
        '    <select id="dev-color"></select>',
        '    <input type="text" id="dev-color-other" maxlength="60" placeholder="Escribe el color" hidden>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="dev-memory">Memoria (GB)</label>',
        '    <select id="dev-memory"></select>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="dev-battery">Batería (%)</label>',
        '    <input type="number" id="dev-battery" min="0" max="100" step="1">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="dev-condition">Condición</label>',
        '    <select id="dev-condition">',
        '      <option value="nuevo">Nuevo</option>',
        '      <option value="exhibicion">Exhibición</option>',
        '      <option value="recibido">Recibido</option>',
        '    </select>',
        '  </div>',
        '  <div class="form-group" id="dev-sim-group" hidden>',
        '    <label for="dev-sim">SIM</label>',
        '    <select id="dev-sim">',
        '      <option value="">Sin definir</option>',
        '      <option value="fisica">Física</option>',
        '      <option value="digital">Digital</option>',
        '    </select>',
        '  </div>',
        '  <div class="span-2" id="dev-specs" hidden>',
        '    <div class="form-grid">',
        '      <div class="form-group">',
        '        <label for="dev-serial-number">Serial del fabricante</label>',
        '        <input type="text" id="dev-serial-number" maxlength="120" placeholder="El serial grabado en el equipo">',
        '      </div>',
        '      <div class="form-group">',
        '        <label for="dev-processor">Procesador</label>',
        '        <input type="text" id="dev-processor" maxlength="120" placeholder="Ej. Intel Core i7 13ª gen">',
        '      </div>',
        '      <div class="form-group">',
        '        <label for="dev-ram">RAM (GB)</label>',
        '        <input type="number" id="dev-ram" min="1" max="4096" step="1">',
        '      </div>',
        '      <div class="form-group">',
        '        <label for="dev-storage">Almacenamiento (GB)</label>',
        '        <input type="number" id="dev-storage" min="1" max="100000" step="1">',
        '      </div>',
        '      <div class="form-group">',
        '        <label for="dev-screen">Pantalla (pulgadas)</label>',
        '        <input type="number" id="dev-screen" min="0.1" max="40" step="0.1">',
        '      </div>',
        '    </div>',
        '    <span class="form-hint">Los portátiles se identifican con un código LAP- generado; el serial real del fabricante queda en su campo.</span>',
        '  </div>',
        '  <div class="span-2 dev-form-section">Estado del equipo</div>',
        warningsFieldHtml(),
        '  <div class="form-group">',
        '    <label class="checkbox-row"><input type="checkbox" id="dev-repair-pending"><span>Reparación pendiente</span></label>',
        '    <span class="form-hint">Aparecerá en Mantenimientos para enviarlo a servicio.</span>',
        '  </div>',
        '  <div class="form-group" id="dev-repair-type-group"' + ((existing && existing.repair_pending) ? '' : ' hidden') + '>',
        '    <label for="dev-repair-type">Tipo de reparación <span class="required">*</span></label>',
        '    <select id="dev-repair-type">' + repairOptsHtml + '</select>',
        '    <span class="form-hint">Saldrá impreso en la etiqueta de reparación para el taller.</span>',
        '  </div>',
        '  <div class="span-2 dev-form-section">Precios</div>',
        '  <div class="form-group">',
        '    <label for="dev-purchase">Costo de compra</label>',
        '    <input type="number" id="dev-purchase" min="0" step="0.01" value="0">',
        !isEdit || existing.cost_pending
          ? '    <label class="checkbox-row mt-1"><input type="checkbox" id="dev-cost-pending"' + (isEdit ? ' checked' : '') + '><span>Pendiente de costo de compra</span></label>' +
            '    <span class="form-hint">Queda en la pestaña Costos pendientes hasta que lo agregues.</span>'
          : '',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="dev-sale">Precio de venta</label>',
        '    <input type="number" id="dev-sale" min="0" step="0.01" value="0">',
        '  </div>',
        skipExpenseField('dev-skip-expense', isEdit ? existing.skip_expense : skipExpense),
        '  <div class="span-2 dev-form-section">Deuda con proveedor</div>',
        isEdit ? [
          '  <div class="form-group">',
          '    <label class="checkbox-row"><input type="checkbox" id="dev-debt-pending"><span>Deuda pendiente</span></label>',
          '    <span class="form-hint">Queda en la lista de Deudas pendientes, donde se definen el costo y la deuda.</span>',
          '  </div>',
        ].join('') : [
          '  <div class="form-group">',
          '    <label class="checkbox-row"><input type="checkbox" id="dev-has-debt"><span>Tiene deuda</span></label>',
          '    <span class="form-hint">Actívalo si el equipo se ingresó con una deuda completa (monto y proveedor).</span>',
          '  </div>',
          '  <div class="form-group">',
          '    <label class="checkbox-row"><input type="checkbox" id="dev-debt-pending"><span>Deuda pendiente</span></label>',
          '    <span class="form-hint">Asigna solo el proveedor; el costo y la deuda se definirán en el módulo Deudas.</span>',
          '  </div>',
          '  <div class="span-2" id="dev-debt-fields" hidden>',
          '    <div style="background: var(--surface-2); border: 1px solid var(--line); padding: 14px; border-radius: 8px;">',
          '      <div style="font-weight: 600; margin-bottom: 10px; color: var(--ink); display: flex; align-items: center; gap: 6px;">',
          '        <svg viewBox="0 0 24 24" style="width:16px;height:16px;stroke:currentColor;fill:none;stroke-width:2;"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6"/><path d="M9 12h6"/><path d="M9 16h3"/></svg>',
          '        <span id="dev-debt-section-title">Asignar Deuda al Proveedor</span>',
          '      </div>',
          '      <div class="form-grid">',
          '        <div class="form-group span-2">',
          '          <label for="dev-debt-supplier">Proveedor <span class="required">*</span></label>',
          '          <select id="dev-debt-supplier">',
          '            <option value="">Cargando proveedores…</option>',
          '          </select>',
          '          <span class="form-hint">Selecciona el proveedor de la lista o elige \"+ Registrar nuevo proveedor\".</span>',
          '        </div>',
          '        <div class="span-2" id="dev-debt-new-supplier-panel" hidden style="background: var(--surface-2); padding: 10px; border-radius: 6px; border: 1px dashed var(--line-strong, var(--line)); margin-bottom: 8px;">',
          '          <div style="font-size: 12px; font-weight: 600; margin-bottom: 6px; color: var(--ink);">Datos del nuevo proveedor</div>',
          '          <div class="form-grid">',
          '            <div class="form-group">',
          '              <label for="dev-debt-new-name">Nombre o Razón Social <span class="required">*</span></label>',
          '              <input type="text" id="dev-debt-new-name" maxlength="150" placeholder="Ej. Distribuidor Móvil o Carlos Pérez">',
          '            </div>',
          '            <div class="form-group">',
          '              <label for="dev-debt-new-doc">Documento / NIT</label>',
          '              <input type="text" id="dev-debt-new-doc" maxlength="30" placeholder="Ej. 901234567 o 1098765432">',
          '            </div>',
          '            <div class="form-group">',
          '              <label for="dev-debt-new-phone">Teléfono (opcional)</label>',
          '              <input type="tel" id="dev-debt-new-phone" maxlength="30" placeholder="Ej. 3001234567">',
          '            </div>',
          '          </div>',
          '        </div>',
          '        <div class="span-2 form-grid" id="dev-debt-extra-fields" style="margin:0;padding:0;">',
          '          <div class="form-group">',
          '            <label for="dev-debt-amount">Monto de la deuda <span class="required">*</span></label>',
          '            <input type="number" id="dev-debt-amount" min="0" step="0.01" value="0" placeholder="0.00">',
          '            <span class="form-hint">Saldo que se le debe al proveedor por este equipo.</span>',
          '          </div>',
          '          <div class="form-group">',
          '            <label for="dev-debt-due">Fecha límite de pago (opcional)</label>',
          '            <input type="date" id="dev-debt-due">',
          '            <span class="form-hint">Fecha pactada para saldar la deuda.</span>',
          '          </div>',
          '          <div class="form-group span-2">',
          '            <label for="dev-debt-notes">Observaciones de la deuda (opcional)</label>',
          '            <input type="text" id="dev-debt-notes" maxlength="500" placeholder="Ej. Factura #123, crédito a 30 días...">',
          '          </div>',
          '        </div>',
          '      </div>',
          '    </div>',
          '  </div>',
        ].join(''),
        '  <div class="form-group span-2">',
        '    <label for="dev-observations">Observaciones</label>',
        '    <textarea id="dev-observations" maxlength="2000"></textarea>',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: isEdit ? 'Guardar cambios' : 'Registrar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        window.DeviceCatalog.bindForm(catalogFields());
        if (isEdit) {
          el('dev-imei').value = existing.imei;
          window.DeviceCatalog.apply(catalogFields(), existing);
          if (el('dev-battery')) {
            el('dev-battery').value = existing.battery_percent == null ? '' : existing.battery_percent;
          }
          if (el('dev-condition')) el('dev-condition').value = existing.condition || 'nuevo';
          if (el('dev-purchase')) {
            el('dev-purchase').value = existing.purchase_price == null ? 0 : existing.purchase_price;
          }
          if (el('dev-sale')) el('dev-sale').value = existing.sale_price == null ? 0 : existing.sale_price;
          if (el('dev-sim')) el('dev-sim').value = existing.sim_type || '';
          setWarnings(existing.warnings);
          if (el('dev-repair-pending')) {
            el('dev-repair-pending').checked = !!existing.repair_pending;
          }
          if (el('dev-debt-pending')) el('dev-debt-pending').checked = !!existing.debt_pending;
          if (el('dev-observations')) el('dev-observations').value = existing.observations || '';
          fillSpecs(existing);
        }
        if (!isEdit) syncImeiMode();
        syncSimMode();
        syncDebtPendingMode();
        syncCostPending();
        if (el('dev-cost-pending')) {
          el('dev-cost-pending').addEventListener('change', function () {
            // Es una u otra: con deuda, el costo se define en Deudas.
            ['dev-has-debt', 'dev-debt-pending'].forEach(function (id) {
              const box = el(id);
              if (box && box.checked && el('dev-cost-pending').checked) {
                box.checked = false;
                box.dispatchEvent(new window.Event('change'));
              }
            });
            syncCostPending();
          });
          ['dev-has-debt', 'dev-debt-pending'].forEach(function (id) {
            if (!el(id)) return;
            el(id).addEventListener('change', function () {
              if (!el(id).checked || !el('dev-cost-pending').checked) return;
              el('dev-cost-pending').checked = false;
              syncCostPending();
            });
          });
        }
        syncSpecsMode();
        if (el('dev-category')) {
          el('dev-category').addEventListener('change', function () {
            if (!isEdit) syncImeiMode();
            syncSimMode();
            syncSpecsMode();
            if (!isEdit) lookupInventoryImei(el('dev-imei').value);
          });
        }
        if (el('dev-imei') && !isEdit) {
          el('dev-imei').addEventListener('input', App.debounce(function () {
            lookupInventoryImei(el('dev-imei').value);
          }, 450));
        }
        const devImeiCam = el('btn-dev-imei-cam');
        if (devImeiCam && !isEdit) {
          devImeiCam.addEventListener('click', function () {
            App.openCameraScanner(function (code) {
              const imeiInput = el('dev-imei');
              if (imeiInput) {
                imeiInput.value = code;
                lookupInventoryImei(code);
              }
            }, { title: 'Escanear IMEI del equipo' }).catch(function (err) {
              console.warn('Camera scanner:', err);
            });
          });
        }
        if (el('dev-has-warnings')) {
          el('dev-has-warnings').addEventListener('change', syncWarningsList);
        }
        const repToggle = el('dev-repair-pending');
        const repGroup = el('dev-repair-type-group');
        if (repToggle && repGroup) {
          repToggle.addEventListener('change', function () {
            repGroup.hidden = !repToggle.checked;
          });
        }

        if (isEdit) {
          if (el('dev-debt-pending')) {
            el('dev-debt-pending').addEventListener('change', syncDebtPendingMode);
          }
        } else {
          const supplierSelect = el('dev-debt-supplier');
          loadSuppliersList().then(function () {
            populateSupplierSelect(supplierSelect);
          });

          if (supplierSelect) {
            supplierSelect.addEventListener('change', function () {
              const newPanel = el('dev-debt-new-supplier-panel');
              if (newPanel) {
                newPanel.hidden = (supplierSelect.value !== '__new__');
                if (supplierSelect.value === '__new__') {
                  const nameInput = el('dev-debt-new-name');
                  if (nameInput) nameInput.focus();
                }
              }
            });
          }

          const hasDebtBox = el('dev-has-debt');
          const debtPendingBox = el('dev-debt-pending');
          const debtFields = el('dev-debt-fields');
          const debtExtraFields = el('dev-debt-extra-fields');
          const debtTitle = el('dev-debt-section-title');
          const purchaseInput = el('dev-purchase');
          const debtAmountInput = el('dev-debt-amount');

          function syncDebtUI() {
            const hasDebt = !!(hasDebtBox && hasDebtBox.checked);
            const debtPending = !!(debtPendingBox && debtPendingBox.checked);
            const active = hasDebt || debtPending;

            if (debtFields) debtFields.hidden = !active;

            if (debtPending) {
              // Modo deuda pendiente: solo se solicita proveedor
              if (debtExtraFields) debtExtraFields.hidden = true;
              if (debtTitle) debtTitle.textContent = 'Asignar Proveedor a Deuda Pendiente';
              if (purchaseInput) {
                if (purchaseInput.dataset.forced === undefined) {
                  purchaseInput.dataset.forced = purchaseInput.value || '';
                }
                purchaseInput.value = 1;
                purchaseInput.disabled = true;
              }
            } else if (hasDebt) {
              // Modo tiene deuda: monto, fecha, notas y proveedor
              if (debtExtraFields) debtExtraFields.hidden = false;
              if (debtTitle) debtTitle.textContent = 'Registrar Deuda con Proveedor';
              if (purchaseInput) {
                purchaseInput.disabled = false;
                if (purchaseInput.dataset.forced !== undefined) {
                  purchaseInput.value = purchaseInput.dataset.forced;
                  delete purchaseInput.dataset.forced;
                }
                if (debtAmountInput && Number(debtAmountInput.value || 0) === 0 && Number(purchaseInput.value || 0) > 0) {
                  debtAmountInput.value = purchaseInput.value;
                }
              }
            } else {
              if (debtExtraFields) debtExtraFields.hidden = false;
              if (purchaseInput) {
                purchaseInput.disabled = false;
                if (purchaseInput.dataset.forced !== undefined) {
                  purchaseInput.value = purchaseInput.dataset.forced;
                  delete purchaseInput.dataset.forced;
                }
              }
            }
          }

          if (hasDebtBox) {
            hasDebtBox.addEventListener('change', function () {
              if (hasDebtBox.checked && debtPendingBox) {
                debtPendingBox.checked = false;
              }
              syncDebtUI();
              if (hasDebtBox.checked && supplierSelect) supplierSelect.focus();
            });
          }

          if (debtPendingBox) {
            debtPendingBox.addEventListener('change', function () {
              if (debtPendingBox.checked && hasDebtBox) {
                hasDebtBox.checked = false;
              }
              syncDebtUI();
              if (debtPendingBox.checked && supplierSelect) supplierSelect.focus();
            });
          }

          if (purchaseInput && debtAmountInput) {
            purchaseInput.addEventListener('input', function () {
              const active = hasDebtBox && hasDebtBox.checked;
              if (active && Number(debtAmountInput.value || 0) === 0) {
                debtAmountInput.value = purchaseInput.value;
              }
            });
          }
        }
      },
      preConfirm: function () {
        const imei = (el('dev-imei').value || '').trim();
        const brand = window.DeviceCatalog.read(el('dev-brand'), el('dev-brand-other'));
        const model = window.DeviceCatalog.read(el('dev-model'), el('dev-model-other'));
        if (el('dev-has-warnings') && el('dev-has-warnings').checked && !el('dev-warnings-group').hidden && !readWarnings().length) {
          window.Swal.showValidationMessage('Selecciona al menos un aviso o desmarca «El teléfono tiene avisos».');
          return false;
        }
        if (!isEdit) {
          const optional = categoryAllowsGeneratedCode(el('dev-category'));
          if (!imei && !optional) {
            window.Swal.showValidationMessage('El IMEI es obligatorio para esta categoría.');
            return false;
          }
          if (imei && !/^\d{15}$/.test(imei) && !window.DeviceCatalog.isGeneratedSerial(imei)) {
            window.Swal.showValidationMessage('Escribe un IMEI de 15 dígitos o un código TAB-/REL-/LAP- válido.');
            return false;
          }
        }
        if (!brand || !model) {
          window.Swal.showValidationMessage('Selecciona o escribe la marca y el modelo.');
          return false;
        }

        const hasDebt = !isEdit && el('dev-has-debt') && el('dev-has-debt').checked;
        const debtPending = isEdit ? (el('dev-debt-pending') && el('dev-debt-pending').checked) : (!isEdit && el('dev-debt-pending') && el('dev-debt-pending').checked);
        const debtActive = !isEdit && (hasDebt || debtPending);

        let creditorPersonId = null;
        let creditorName = '';
        let debtAmount = 0;
        let newSupplierData = null;

        if (debtActive) {
          const supVal = (el('dev-debt-supplier') ? el('dev-debt-supplier').value : '').trim();
          if (!supVal) {
            window.Swal.showValidationMessage('Selecciona un proveedor de la lista para asignarle la deuda.');
            return false;
          }

          if (supVal === '__new__') {
            const newName = (el('dev-debt-new-name') ? el('dev-debt-new-name').value : '').trim();
            if (!newName) {
              window.Swal.showValidationMessage('Escribe el nombre o razón social del nuevo proveedor.');
              return false;
            }
            newSupplierData = {
              name: newName,
              doc: (el('dev-debt-new-doc') ? el('dev-debt-new-doc').value : '').trim(),
              phone: (el('dev-debt-new-phone') ? el('dev-debt-new-phone').value : '').trim(),
            };
            creditorName = newName;
          } else if (supVal.startsWith('name:')) {
            creditorName = supVal.substring(5);
          } else {
            creditorPersonId = Number(supVal);
            const found = (local.suppliers || []).find(function (s) {
              return Number(s.creditor_person_id || s.id) === creditorPersonId;
            });
            creditorName = found ? found.name : '';
          }

          if (hasDebt) {
            debtAmount = Number(el('dev-debt-amount') ? el('dev-debt-amount').value : 0);
            if (!Number.isFinite(debtAmount) || debtAmount <= 0) {
              window.Swal.showValidationMessage('Escribe el monto de la deuda para asignarla al proveedor.');
              return false;
            }
          } else {
            debtAmount = 0;
          }
        }

        let purchasePrice = Number(el('dev-purchase') ? el('dev-purchase').value : 0);
        if (debtPending) {
          purchasePrice = 1;
        } else if (hasDebt && purchasePrice <= 0) {
          purchasePrice = debtAmount;
        }

        const costPending = !!(el('dev-cost-pending') && el('dev-cost-pending').checked);
        if (isEdit && existing.cost_pending && !costPending && !debtPending && !(purchasePrice > 0)) {
          window.Swal.showValidationMessage('Escribe el costo de compra o déjalo como pendiente.');
          return false;
        }

        const payload = {
          category_id: Number(el('dev-category').value),
          cost_pending: costPending,
          brand: brand,
          model: model,
          color: window.DeviceCatalog.read(el('dev-color'), el('dev-color-other')),
          memory_gb: el('dev-memory').value ? Number(el('dev-memory').value) : null,
          battery_percent: el('dev-battery').value ? Number(el('dev-battery').value) : null,
          condition: el('dev-condition').value,
          repair_pending: el('dev-repair-pending').checked,
          repair_type_id: el('dev-repair-pending').checked && el('dev-repair-type') ? (Number(el('dev-repair-type').value) || null) : null,
          sim_type: el('dev-sim') && !el('dev-sim-group').hidden ? (el('dev-sim').value || null) : null,
          warnings: readWarnings(),
          debt_pending: !!debtPending,
          purchase_price: debtPending ? 1 : purchasePrice,
          sale_price: Number(el('dev-sale').value || 0),
          observations: (el('dev-observations').value || '').trim(),
        };

        if (el('dev-specs') && !el('dev-specs').hidden) {
          const specs = readSpecs();
          payload.serial_number = specs.serial_number;
          payload.processor = specs.processor;
          payload.ram_gb = specs.ram_gb;
          payload.storage_gb = specs.storage_gb;
          payload.screen_inches = specs.screen_inches;
        }

        if (el('dev-skip-expense')) payload.skip_expense = el('dev-skip-expense').checked;

        if (isEdit) return payload;

        payload.store_id = storeId();
        payload.imei = imei;
        payload.has_debt = !!hasDebt;
        payload.debt_amount = hasDebt ? debtAmount : 0;
        payload.debt_creditor_person_id = creditorPersonId;
        payload.debt_creditor_name = creditorName;
        payload.supplier_id = creditorPersonId;
        payload.supplier_name = creditorName;
        payload.debt_due_date = hasDebt && el('dev-debt-due') ? (el('dev-debt-due').value || null) : null;
        payload.debt_notes = hasDebt && el('dev-debt-notes') ? (el('dev-debt-notes').value || '').trim() : null;
        if (newSupplierData) {
          payload._new_supplier = newSupplierData;
        }
        return payload;
      },
    }, async function (value) {
      const payload = Object.assign({}, value);
      const supplier = payload._new_supplier;
      delete payload._new_supplier;

      if (supplier) {
        const supplierKey = JSON.stringify(supplier);
        try {
          if (!createdSupplier || createdSupplier.key !== supplierKey) {
            const person = await App.api('/api/people', {
              method: 'POST',
              body: {
                first_name: supplier.name,
                last_name: '.',
                document_type: (supplier.doc && supplier.doc.length > 9) ? 'NIT' : 'CC',
                document_number: supplier.doc || ('PROV-' + Date.now().toString().slice(-8)),
                phone: supplier.phone || null,
                is_supplier: true,
                is_customer: false,
              },
            });
            createdSupplier = { key: supplierKey, id: person.id, name: person.full_name || supplier.name };
            local.suppliers.push({
              id: person.id,
              creditor_person_id: person.id,
              name: createdSupplier.name,
              doc: person.document_number,
              phone: person.phone,
            });
          }
          payload.debt_creditor_person_id = createdSupplier.id;
          payload.debt_creditor_name = createdSupplier.name;
          payload.supplier_id = createdSupplier.id;
          payload.supplier_name = createdSupplier.name;
        } catch (supErr) {
          console.warn('Error al registrar nuevo proveedor, continuando con acreedor por nombre:', supErr);
        }
      }

      return isEdit
        ? App.api('/api/inventory/devices/' + existing.id, { method: 'PUT', body: payload })
        : App.api('/api/inventory/devices', { method: 'POST', body: payload });
    }).then(async function (result) {
      if (!result.isConfirmed) return;
      try {
        const device = result.saved;
        await Promise.all([refreshTab('devices'), refreshTab('costs'), loadSummary(), loadPosition()]);
        if (isEdit) {
          const editPrompt = await App.fire({
            icon: 'success',
            title: 'Dispositivo actualizado',
            html: '<p>' + App.escapeHtml((device.brand + ' ' + device.model).trim()) + '</p>' +
              '<p class="small muted">' + window.DeviceCatalog.serialLabel(device.imei) + ' ' +
              App.escapeHtml(device.imei) + '</p>' +
              (device.debt_pending
                ? '<p class="small muted">Sigue con deuda pendiente: defínela en el módulo Deudas.</p>'
                : ''),
            showCancelButton: true,
            confirmButtonText: 'Imprimir etiqueta',
            cancelButtonText: 'Cerrar',
            reverseButtons: true,
          });
          if (editPrompt.isConfirmed) {
            window.location.href = '/etiquetas?device=' + device.id;
          }
          return;
        }
        const debtLine = result.value.has_debt
          ? '<p class="small">Deuda asignada al proveedor: <strong>' +
            App.escapeHtml(result.value.debt_creditor_name || 'Proveedor') + '</strong> por <strong>' +
            App.formatMoney(result.value.debt_amount) + '</strong></p>'
          : (result.value.debt_pending
            ? '<p class="small">Deuda pendiente asignada al proveedor: <strong>' +
              App.escapeHtml(result.value.supplier_name || result.value.debt_creditor_name || 'Proveedor') +
              '</strong>. Se definirá el monto en el módulo Deudas.</p>'
            : '');
        const repairLine = device.repair_pending
          ? '<p class="small" style="font-weight:700;color:var(--primary,#e02424);">⚠️ Marcado como: Proceso (Reparación pendiente)</p>'
          : '';
        const generated = window.DeviceCatalog.isGeneratedSerial(device.imei);
        const prompt = await App.fire({
          icon: 'success',
          title: device.reactivated ? 'Dispositivo reactivado' : 'Dispositivo registrado',
          html: '<p>' + App.escapeHtml((device.brand + ' ' + device.model).trim()) + '</p>' +
            '<p class="small muted">' + window.DeviceCatalog.serialLabel(device.imei) + ' ' +
            App.escapeHtml(device.imei) + (generated ? ' · código generado' : '') + '</p>' +
            (device.reactivated ? '<p class="small muted">El equipo había sido vendido y volvió al inventario.</p>' : '') +
            repairLine +
            debtLine +
            (device.cost_pending ? '<p class="small">Quedó en Costos pendientes para agregarle el costo de compra.</p>' : '') +
            (device.skip_expense ? '<p class="small">No se registró como gasto.</p>' : ''),
          showCancelButton: true,
          confirmButtonText: device.repair_pending ? 'Imprimir etiqueta de proceso' : 'Imprimir etiqueta',
          cancelButtonText: 'Cerrar',
          reverseButtons: true,
        });
        if (prompt.isConfirmed) {
          window.location.href = '/etiquetas?device=' + device.id;
        }
      } catch (error) {
        App.closeLoading();
        await App.showError(error);
      }
    });
  }

  function adjustForm(row) {
    if (!row) return;
    const noStock = !row.id;
    if (noStock) {
      App.fire({ icon: 'info', title: 'Sin registro de stock', text: 'Selecciona la tienda correspondiente.' });
      return;
    }
    App.formFire({
      title: 'Ajustar stock',
      html: [
        '<p class="small muted">' + App.escapeHtml(row.product_name) + ' · ' + App.escapeHtml(row.store_name) + '</p>',
        '<div class="form-grid">',
        '  <div class="form-group">',
        '    <label for="adj-type">Movimiento</label>',
        '    <select id="adj-type">',
        '      <option value="entrada">Entrada</option>',
        '      <option value="salida">Salida</option>',
        '      <option value="ajuste">Ajuste a cantidad</option>',
        '    </select>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="adj-quantity">Cantidad</label>',
        '    <input type="number" id="adj-quantity" min="0" step="1" value="1">',
        '    <span class="form-hint">Actual: ' + row.quantity + ' unidades.</span>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="adj-cost">Costo unitario (opcional)</label>',
        '    <input type="number" id="adj-cost" min="0" step="0.01" value="' + (row.cost || 0) + '">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="adj-min">Stock mínimo</label>',
        '    <input type="number" id="adj-min" min="0" step="1" value="' + row.min_quantity + '">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="adj-reason">Motivo <span class="required">*</span></label>',
        '    <input type="text" id="adj-reason" maxlength="300" placeholder="Ej. compra a proveedor, conteo físico">',
        '  </div>',
        skipExpenseField('adj-skip-expense', false),
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Guardar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const type = el('adj-type').value;
        const quantity = Number(el('adj-quantity').value);
        const reason = (el('adj-reason').value || '').trim();
        if (!Number.isInteger(quantity) || quantity < 0 || (type !== 'ajuste' && quantity < 1)) {
          window.Swal.showValidationMessage('Escribe una cantidad válida.');
          return false;
        }
        if (reason.length < 3) {
          window.Swal.showValidationMessage('Escribe el motivo del movimiento.');
          return false;
        }
        return {
          store_id: row.store_id,
          catalog_product_id: row.catalog_product_id,
          movement_type: type,
          quantity: quantity,
          reason: reason,
          unit_cost: el('adj-cost').value === '' ? null : Number(el('adj-cost').value),
          min_quantity: Number(el('adj-min').value || 0),
          skip_expense: !!(el('adj-skip-expense') && el('adj-skip-expense').checked),
        };
      },
    }, function (value) {
      return App.api('/api/inventory/adjust', { method: 'POST', body: value });
    }).then(async function (result) {
      if (!result.isConfirmed) return;
      try {
        App.toast('Inventario actualizado.');
        await Promise.all([refreshTab('stock'), refreshTab('movements'), loadSummary(), loadPosition()]);
      } catch (error) {
        App.closeLoading();
        await App.showError(error);
      }
    });
  }

  function minForm(row) {
    App.formFire({
      title: 'Stock mínimo',
      html: [
        '<p class="small muted">' + App.escapeHtml(row.product_name) + ' · ' + App.escapeHtml(row.store_name) + '</p>',
        '<div class="form-group">',
        '  <label for="min-value">Cantidad mínima</label>',
        '  <input type="number" id="min-value" min="0" step="1" value="' + row.min_quantity + '">',
        '  <span class="form-hint">Con 0 se desactiva la alerta de stock bajo.</span>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Guardar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const value = Number(el('min-value').value);
        if (!Number.isInteger(value) || value < 0) {
          window.Swal.showValidationMessage('Escribe un mínimo válido.');
          return false;
        }
        return value;
      },
    }, function (value) {
      return App.api('/api/inventory/min-stock', {
        method: 'PUT',
        body: {
          store_id: row.store_id,
          catalog_product_id: row.catalog_product_id,
          min_quantity: value,
        },
      });
    }).then(async function (result) {
      if (!result.isConfirmed) return;
      try {
        App.toast('Mínimo actualizado.');
        await Promise.all([refreshTab('stock'), loadSummary(), loadPosition()]);
      } catch (error) {
        App.closeLoading();
        await App.showError(error);
      }
    });
  }

  async function showHistory(deviceId) {
    try {
      const events = await App.api('/api/inventory/devices/' + deviceId + '/events');
      const html = events.length
        ? '<div class="timeline">' + events.map(function (event) {
          return '<div class="timeline-item">' +
            '<span class="timeline-date">' + App.escapeHtml(App.formatDateTime(event.created_at)) + '</span>' +
            '<strong>' + App.escapeHtml(event.event_type) + '</strong>' +
            '<p>' + App.escapeHtml(event.description || '') + '</p>' +
            '</div>';
        }).join('') + '</div>'
        : '<p class="muted small">Este equipo no tiene eventos registrados.</p>';
      App.fire({
        title: 'Historial del equipo',
        html: html,
        width: 640,
        confirmButtonText: 'Cerrar',
      });
    } catch (error) {
      await App.showError(error);
    }
  }

  function bindEvents() {
    el('btn-inventory-refresh').addEventListener('click', function () {
      loadAll().catch(App.showError);
    });
    el('btn-new-device').addEventListener('click', function () {
      deviceForm();
    });
    el('btn-mount-inventory').addEventListener('click', function () {
      deviceForm(null, true);
    });
    function openInventoryCam() {
      App.openCameraScanner(function (code) {
        scan(code);
      }, {
        title: 'Inventario · Escanear IMEI o código',
        targetInput: '#scan-input'
      }).catch(function (err) {
        console.warn('Camera scanner:', err);
      });
    }

    const scanCamBtn = el('btn-scan-cam');
    if (scanCamBtn) scanCamBtn.addEventListener('click', openInventoryCam);
    const scanCamIconBtn = el('btn-scan-cam-icon');
    if (scanCamIconBtn) scanCamIconBtn.addEventListener('click', openInventoryCam);

    el('btn-scan').addEventListener('click', function () {
      scan(el('scan-input').value).then(function () {
        el('scan-input').value = '';
      });
    });
    window.App.attachScanner('#scan-input', function (code) {
      scan(code);
    });

    document.querySelectorAll('.tab[data-tab]').forEach(function (button) {
      button.addEventListener('click', function () {
        switchTab(button.getAttribute('data-tab'));
      });
    });

    document.querySelectorAll('[data-capital-type]').forEach(function (button) {
      button.addEventListener('click', function () {
        switchCapitalType(button.getAttribute('data-capital-type'));
      });
    });
    el('btn-capital-fix').addEventListener('click', function () {
      fixCapitalBase().catch(App.showError);
    });
    el('btn-capital-income').addEventListener('click', function () {
      capitalMovement('ingreso').catch(App.showError);
    });
    el('btn-capital-expense').addEventListener('click', function () {
      capitalMovement('egreso').catch(App.showError);
    });
    const btnCapPersonal = el('btn-capital-personal');
    if (btnCapPersonal) {
      btnCapPersonal.addEventListener('click', function () {
        addPersonalExpense().catch(App.showError);
      });
    }
    const btnCapDebt = el('btn-capital-debt');
    if (btnCapDebt) {
      btnCapDebt.addEventListener('click', function () {
        addBusinessDebt().catch(App.showError);
      });
    }
    el('capital-movements').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action="del-movement"]');
      if (!button) return;
      deleteCapitalMovement(Number(button.getAttribute('data-id'))).catch(App.showError);
    });

    const btnAddGasto = el('btn-personal-add');
    if (btnAddGasto) {
      btnAddGasto.addEventListener('click', function () {
        addPersonalExpense().catch(App.showError);
      });
    }
    const btnAddDebt = el('btn-debt-add');
    if (btnAddDebt) {
      btnAddDebt.addEventListener('click', function () {
        addBusinessDebt().catch(App.showError);
      });
    }
    const btnPersonalToggle = el('btn-personal-toggle');
    if (btnPersonalToggle) {
      btnPersonalToggle.addEventListener('click', function () {
        setPersonalCollapsed(!isPersonalCollapsed());
      });
    }
    const personalTbody = el('personal-tbody');
    if (personalTbody) {
      personalTbody.addEventListener('click', function (event) {
        const btnDel = event.target.closest('button[data-action="del-personal"]');
        if (btnDel) {
          deletePersonalExpense(Number(btnDel.getAttribute('data-id'))).catch(App.showError);
          return;
        }
        const btnPay = event.target.closest('button[data-action="pay-personal"]');
        if (btnPay) {
          payBusinessDebt(Number(btnPay.getAttribute('data-id'))).catch(App.showError);
          return;
        }
        const btnView = event.target.closest('button[data-action="view-personal-payments"]');
        if (btnView) {
          viewDebtPayments(Number(btnView.getAttribute('data-id'))).catch(App.showError);
          return;
        }
      });
    }

    el('stock-search').addEventListener('input', App.debounce(function () {
      loadStock().catch(App.showError);
    }, 350));
    ['stock-category', 'stock-low', 'stock-zero'].forEach(function (id) {
      el(id).addEventListener('change', function () {
        loadStock().catch(App.showError);
      });
    });
    el('device-search').addEventListener('input', App.debounce(function () {
      loadDevices().catch(App.showError);
    }, 350));
    ['device-status', 'device-category'].forEach(function (id) {
      el(id).addEventListener('change', function () {
        loadDevices().catch(App.showError);
      });
    });

    el('stock-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const row = local.stock.find(function (item) {
        return item.id === Number(button.getAttribute('data-id'));
      });
      if (!row) return;
      if (button.getAttribute('data-action') === 'adjust') adjustForm(row);
      else minForm(row);
    });
    el('costs-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-id]');
      if (!button) return;
      const device = local.costs.find(function (item) { return item.id === Number(button.getAttribute('data-id')); });
      if (device) addCost(device).catch(App.showError);
    });
    el('devices-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const action = button.getAttribute('data-action');
      const deviceId = Number(button.getAttribute('data-id'));
      if (action === 'history') {
        showHistory(deviceId);
        return;
      }
      if (action === 'edit') {
        if (!App.isAdmin()) return;
        const device = local.devices.find(function (item) {
          return item.id === deviceId;
        });
        if (device) deviceForm(device);
        return;
      }
      if (action === 'delete') {
        const target = local.devices.find(function (item) { return item.id === deviceId; });
        if (target) deleteDevice(target).catch(App.showError);
      }
    });
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('inventory_view'))) return;

    try {
      await App.initStorePicker('page-store', function () {
        loadAll().catch(App.showError);
      });
      bindEvents();
      el('tab-btn-costs').hidden = !App.isAdmin();
      el('tab-btn-deleted').hidden = !App.isAdmin();
      const filters = Promise.all([
        App.api('/api/catalog/categories?include_inactive=1'),
        App.api('/api/repair-types').catch(function () { return []; }),
      ]).then(function ([cats, repairs]) {
        local.categories = cats;
        local.repairTypes = Array.isArray(repairs) ? repairs : (repairs.items || []);
        fillCategorySelects();
        if (local.loaded.stock) renderStock();
        if (local.loaded.devices) renderDevices();
      });
      await Promise.all([
        filters,
        loadAll(),
      ]);
      const params = new URLSearchParams(window.location.search);
      if (params.get('scan')) {
        el('scan-input').value = params.get('scan');
        scan(params.get('scan'));
      }
      App.focusScanner('#scan-input');
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
