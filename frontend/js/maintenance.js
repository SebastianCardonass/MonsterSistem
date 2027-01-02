/* Mantenimientos: órdenes de servicio técnico, vencimientos y retornos */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    orders: [],
    pending: [],
    loading: false,
    options: null,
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

  function buildQuery() {
    const params = [];
    if (storeId()) params.push('store_id=' + encodeURIComponent(storeId()));
    const search = (el('maintenance-search').value || '').trim();
    if (search) params.push('search=' + encodeURIComponent(search));
    const status = el('maintenance-status').value;
    if (status) params.push('status=' + encodeURIComponent(status));
    const origin = el('maintenance-origin').value;
    if (origin) params.push('origin=' + encodeURIComponent(origin));
    if (el('maintenance-overdue').value === 'true') params.push('overdue=true');
    return '/api/maintenance' + (params.length ? '?' + params.join('&') : '');
  }

  function statusBadge(order) {
    let css = 'badge-warning';
    if (order.status === 'devuelto') css = 'badge-active';
    else if (order.status === 'cancelado') css = 'badge-inactive';
    const badge = '<span class="badge ' + css + '">' +
      App.escapeHtml(App.maintenanceStatusLabel(order.status)) + '</span>';
    return order.overdue ? badge + ' <span class="badge badge-danger">Vencido</span>' : badge;
  }

  function deviceSpecs(device) {
    if (!device) return '';
    const parts = [];
    if (device.color) parts.push(device.color);
    if (device.memory_gb) parts.push(device.memory_gb + ' GB');
    if (device.battery_percent != null) parts.push(device.battery_percent + '%');
    parts.push(App.conditionLabel(device.condition));
    return parts.filter(Boolean).join(' · ');
  }

  /* Título e identificador: los equipos de afuera no tienen dispositivo en
     inventario, se muestran con los datos mínimos registrados en la orden. */
  function orderTitle(order) {
    if (order.device && order.device.title) return order.device.title;
    if (order.is_external) {
      return [order.external_brand, order.external_model].filter(Boolean).join(' ').trim();
    }
    return 'Equipo eliminado';
  }

  function orderIdentifier(order) {
    if (order.device) return order.device.imei || '—';
    if (order.is_external) return order.external_serial || '—';
    return '—';
  }

  function renderStats() {
    const active = local.orders.filter(function (order) { return order.status === 'en_servicio'; });
    const overdue = local.orders.filter(function (order) { return order.overdue; });
    const returned = local.orders.filter(function (order) { return order.status === 'devuelto'; });
    const cost = returned.reduce(function (sum, order) { return sum + Number(order.cost || 0); }, 0);
    setText('stat-maintenance-active', String(active.length));
    setText('stat-maintenance-overdue', String(overdue.length));
    setText('stat-maintenance-returned', String(returned.length));
    setText('stat-maintenance-cost', App.formatMoney(cost));
    setText('maintenance-count', local.orders.length + (local.orders.length === 1 ? ' orden' : ' órdenes'));
  }

  function renderOrders() {
    const tbody = el('maintenance-tbody');
    if (!tbody) return;
    renderStats();
    if (!local.orders.length) {
      tbody.innerHTML = '<tr><td colspan="9" class="empty-state"><strong>Sin órdenes</strong>Ajusta los filtros o envía un equipo a servicio.</td></tr>';
      return;
    }
    tbody.innerHTML = local.orders.map(function (order) {
      const device = order.device || {};
      const canAct = order.status === 'en_servicio';
      const actions = [
        '<button class="btn btn-ghost btn-sm" type="button" data-action="view" data-id="' + order.id + '">Ver</button>',
      ];
      if (canAct) {
        actions.push('<button class="btn btn-ghost btn-sm" type="button" data-action="contact" data-id="' + order.id + '">Contactar</button>');
        actions.push('<button class="btn btn-ghost btn-sm" type="button" data-action="return" data-id="' + order.id + '">Devolver</button>');
        actions.push('<button class="btn btn-danger btn-sm" type="button" data-action="cancel" data-id="' + order.id + '">Cancelar</button>');
      }
      if (order.status !== 'cancelado') {
        const labelParam = order.device_id
          ? ('device=' + encodeURIComponent(order.device_id) + '&order=' + encodeURIComponent(order.id))
          : ('order=' + encodeURIComponent(order.id));
        actions.push('<a class="btn btn-ghost btn-sm" href="/etiquetas?' + labelParam + '&mode=process" target="_blank" rel="noopener">Etiqueta</a>');
      }
      if (order.is_external && order.status !== 'cancelado') {
        actions.push('<button class="btn btn-ghost btn-sm" type="button" data-action="invoice" data-id="' + order.id + '">Factura</button>');
      }
      return [
        '<tr>',
        '<td><strong>' + App.escapeHtml(orderTitle(order)) +
          (order.is_external ? ' <span class="badge badge-info">Externo</span>' : '') +
          '</strong>' +
          '<br><span class="cell-muted mono">' + App.escapeHtml(orderIdentifier(order)) + '</span>' +
          (order.is_external && order.customer_name
            ? '<br><span class="cell-muted">' + App.escapeHtml(order.customer_name + (order.customer_phone ? ' · ' + order.customer_phone : '')) + '</span>'
            : '') +
          (deviceSpecs(device) ? '<br><span class="cell-muted">' + App.escapeHtml(deviceSpecs(device)) + '</span>' : '') +
          '</td>',
        '<td>' + App.escapeHtml(order.technician_name || '—') +
          (order.technician_phone ? '<br><span class="cell-muted">' + App.escapeHtml(order.technician_phone) + '</span>' : '') + '</td>',
        '<td>' + App.escapeHtml(order.repair_type_name || '—') +
          '<br><span class="cell-muted">' + Number(order.estimated_hours || 0) + ' h</span></td>',
        '<td class="cell-nowrap">' + App.escapeHtml(App.formatDateTime(order.sent_at)) + '</td>',
        '<td class="cell-nowrap">' + App.escapeHtml(App.formatDateTime(order.due_at)) +
          (order.postponed_until
            ? '<br><span class="cell-muted">Pospuesto: ' + App.escapeHtml(App.formatDateTime(order.postponed_until)) + '</span>'
            : '') + '</td>',
        '<td>' + statusBadge(order) + '</td>',
        '<td class="text-right">' + (order.is_external
          ? '<strong>' + App.formatMoney(order.customer_charge) + '</strong>' +
            '<br><span class="cell-muted">Técnico ' + App.formatMoney(order.cost) + '</span>'
          : (order.cost ? App.formatMoney(order.cost) : '<span class="muted">—</span>')) + '</td>',
        '<td>' + App.escapeHtml(order.store_name || '—') + '</td>',
        '<td><div class="table-actions">' + actions.join('') + '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function loadOrders() {
    if (local.loading) return;
    local.loading = true;
    try {
      local.orders = await App.api(buildQuery());
      renderOrders();
    } catch (error) {
      await App.showError(error);
    } finally {
      local.loading = false;
    }
  }

  function renderPending() {
    const tbody = el('pending-repairs-tbody');
    if (!tbody) return;
    setText(
      'pending-repairs-count',
      local.pending.length + (local.pending.length === 1 ? ' pendiente' : ' pendientes')
    );
    if (!local.pending.length) {
      tbody.innerHTML = '<tr><td colspan="4" class="empty-state"><strong>Sin pendientes</strong>' +
        'Los equipos usados marcados al ingresar aparecerán aquí.</td></tr>';
      return;
    }
    tbody.innerHTML = local.pending.map(function (device) {
      const title = (device.brand + ' ' + device.model).trim();
      const specs = deviceSpecs(device);
      return [
        '<tr>',
        '<td><strong>' + App.escapeHtml(title) + '</strong>' +
          (specs ? '<br><span class="cell-muted">' + App.escapeHtml(specs) + '</span>' : '') +
          '<br><span class="badge badge-warning">Reparación pendiente</span></td>',
        '<td><span class="mono">' + App.escapeHtml(device.imei) + '</span></td>',
        '<td>' + App.escapeHtml(device.store_name || '—') + '</td>',
        '<td><div class="table-actions">' +
          '<button class="btn btn-primary btn-sm" type="button" data-pending-action="service" data-id="' + device.id + '">Enviar a servicio</button>' +
          '<button class="btn btn-ghost btn-sm" type="button" data-pending-action="resolve" data-id="' + device.id + '">Marcar reparado</button>' +
          '<a class="btn btn-ghost btn-sm" href="/etiquetas?device=' + device.id + '&mode=process" target="_blank" rel="noopener">Etiqueta</a>' +
          '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function loadPending() {
    const query = storeId() ? '?store_id=' + encodeURIComponent(storeId()) : '';
    try {
      local.pending = await App.api('/api/maintenance/pending-repairs' + query);
      renderPending();
    } catch (error) {
      await App.showError(error);
    }
  }

  async function loadAll() {
    await Promise.all([loadOrders(), loadPending()]);
  }

  async function resolvePending(device) {
    const result = await App.fire({
      icon: 'question',
      title: '¿Marcar reparación como resuelta?',
      html: '<p><strong>' + App.escapeHtml((device.brand + ' ' + device.model).trim()) + '</strong></p>' +
        '<p class="small muted">IMEI ' + App.escapeHtml(device.imei) + '</p>' +
        '<p class="small">El equipo seguirá en stock y dejará de aparecer en pendientes.</p>',
      showCancelButton: true,
      confirmButtonText: 'Sí, marcar reparado',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
    });
    if (!result.isConfirmed) return;
    App.loading('Actualizando equipo…');
    try {
      await App.api('/api/maintenance/pending-repairs/' + device.id + '/clear', {
        method: 'POST',
        body: {},
      });
      App.closeLoading();
      App.toast('Reparación marcada como resuelta.', 'success');
      await loadPending();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Detalle
  // -----------------------------------------------------------------------
  function detailRow(label, value) {
    return '<div class="row-between"><span class="muted small">' + App.escapeHtml(label) +
      '</span><strong>' + value + '</strong></div>';
  }

  function eventsTimeline(events) {
    if (!events || !events.length) return '<p class="muted small">Sin eventos registrados.</p>';
    return '<div class="timeline">' + events.map(function (event) {
      return '<div class="timeline-item">' +
        '<span class="timeline-date">' + App.escapeHtml(App.formatDateTime(event.created_at)) + '</span>' +
        '<strong>' + App.escapeHtml(App.eventLabel(event.event_type)) + '</strong>' +
        '<p>' + App.escapeHtml(event.description || '') + '</p>' +
        '</div>';
    }).join('') + '</div>';
  }

  function detailHtml(order) {
    const device = order.device || {};
    const external = !!order.is_external;
    const actions = order.status === 'en_servicio'
      ? [
        '<div class="detail-actions">',
        '<button class="btn btn-ghost" type="button" data-order-action="contact">Contactar</button>',
        '<button class="btn btn-ghost" type="button" data-order-action="postpone">Posponer</button>',
        '<button class="btn btn-primary" type="button" data-order-action="return">Devolver equipo</button>',
        '<button class="btn btn-danger" type="button" data-order-action="cancel">Cancelar orden</button>',
        '</div>',
      ].join('')
      : '';
    const labelAction = order.status !== 'cancelado'
      ? '<button class="btn btn-ghost" type="button" data-order-action="label">Imprimir etiqueta</button>'
      : '';
    const printAction = (external && order.status !== 'cancelado') || labelAction
      ? '<div class="detail-actions">' +
        (external && order.status !== 'cancelado'
          ? '<button class="btn btn-ghost" type="button" data-order-action="invoice">Imprimir factura</button>'
          : '') +
        labelAction +
        '</div>'
      : '';
    const identityRows = external
      ? [
        detailRow('Origen', 'Equipo de afuera (no está en inventario)'),
        detailRow('Cliente', App.escapeHtml(order.customer_name || '—')),
        detailRow('Teléfono', App.escapeHtml(order.customer_phone || '—')),
        detailRow('Documento', App.escapeHtml(order.customer_document || '—')),
        detailRow('Color', App.escapeHtml(order.external_color || '—')),
        detailRow(
          order.serial_kind === 'serial' ? 'Serial' : 'IMEI',
          '<span class="mono">' + App.escapeHtml(order.external_serial || '—') + '</span>'
        ),
        detailRow('Cobro al cliente', App.formatMoney(order.customer_charge)),
        detailRow('Forma de pago', App.escapeHtml(App.paymentLabel(order.payment_method))),
      ]
      : [
        detailRow('Estado del equipo', App.escapeHtml(App.deviceStatusLabel(device.status))),
        detailRow('Condición', App.escapeHtml(App.conditionLabel(device.condition))),
        detailRow('Color', App.escapeHtml(device.color || '—')),
        detailRow('Memoria', device.memory_gb ? device.memory_gb + ' GB' : '—'),
        detailRow('Batería', device.battery_percent != null ? device.battery_percent + '%' : '—'),
      ];
    if (external && order.warranty_intake) {
      identityRows.push(
        detailRow('Garantía previa', order.added_to_inventory
          ? 'Sí · ya está en el inventario'
          : 'Registrada sin inventario')
      );
    }
    identityRows.push(detailRow('Tienda', App.escapeHtml(order.store_name || '—')));

    return [
      '<div class="stack">',
      '<div class="row-between">',
      '<div><span class="stat-label">Orden #' + order.id + '</span>' +
        '<p class="detail-title">' + App.escapeHtml(orderTitle(order)) + '</p>' +
        '<p class="cell-muted mono">' + App.escapeHtml(orderIdentifier(order)) + '</p></div>',
      '<div class="detail-badges">' + statusBadge(order) + '</div>',
      '</div>',
      '<div class="detail-grid">',
      identityRows.join(''),
      detailRow('Técnico', App.escapeHtml(order.technician_name || '—') +
        (order.technician_phone ? ' · ' + App.escapeHtml(order.technician_phone) : '')),
      detailRow('Reparación', App.escapeHtml(order.repair_type_name || '—')),
      detailRow('Horas estimadas', Number(order.estimated_hours || 0) + ' h'),
      detailRow('Enviado', App.escapeHtml(App.formatDateTime(order.sent_at))),
      detailRow('Vence', App.escapeHtml(App.formatDateTime(order.due_at))),
      detailRow('Devuelto', App.escapeHtml(App.formatDateTime(order.returned_at))),
      detailRow('Costo técnico', order.cost
        ? App.formatMoney(order.cost) +
          (order.cost_source ? ' · ' + (order.cost_source === 'caja' ? 'de la caja del día' : 'del plante') : '')
        : '—'),
      detailRow('Creado por', App.escapeHtml(order.created_by_name || '—')),
      '</div>',
      order.comment ? '<div><span class="muted small">Comentario de envío</span><p>' + App.escapeHtml(order.comment) + '</p></div>' : '',
      order.notes ? '<div><span class="muted small">Notas</span><p>' + App.escapeHtml(order.notes) + '</p></div>' : '',
      order.contacted_at
        ? '<div class="notice"><span><strong>Contacto:</strong> ' +
          App.escapeHtml(App.formatDateTime(order.contacted_at)) +
          (order.contact_note ? ' · ' + App.escapeHtml(order.contact_note) : '') + '</span></div>'
        : '',
      order.postponed_until
        ? '<div class="notice notice-warning"><span><strong>Pospuesto hasta:</strong> ' +
          App.escapeHtml(App.formatDateTime(order.postponed_until)) + '</span></div>'
        : '',
      '<div><span class="muted small">Historial del equipo</span>' + eventsTimeline(order.events) + '</div>',
      actions,
      printAction,
      '</div>',
    ].join('');
  }

  function bindDetailActions(order) {
    const container = document.querySelector('.swal2-html-container');
    if (!container) return;
    container.addEventListener('click', function (event) {
      const button = event.target.closest('button[data-order-action]');
      if (!button) return;
      const action = button.getAttribute('data-order-action');
      window.Swal.close();
      runOrderAction(action, order);
    });
  }

  async function openDetail(orderId) {
    try {
      const order = await App.api('/api/maintenance/' + orderId);
      await App.fire({
        title: 'Mantenimiento',
        html: detailHtml(order),
        width: 780,
        showCancelButton: true,
        confirmButtonText: 'Cerrar',
        cancelButtonText: 'Volver',
        reverseButtons: true,
        didOpen: function () { bindDetailActions(order); },
      });
    } catch (error) {
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Acciones sobre una orden
  // -----------------------------------------------------------------------
  function promptContact(order, submit) {
    return App.formFire({
      icon: 'question',
      title: 'Registrar contacto',
      html: '<p class="small muted">' + App.escapeHtml(order.device ? order.device.title : 'Orden #' + order.id) + '</p>' +
        '<p class="small">Anota la respuesta del técnico.</p>',
      input: 'textarea',
      inputPlaceholder: 'Ej.: Confirmó que el repuesto llega mañana.',
      inputAttributes: { maxlength: '500', 'aria-label': 'Nota de contacto' },
      showCancelButton: true,
      confirmButtonText: 'Guardar contacto',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function (value) {
        const note = String(value || '').trim();
        if (note.length < 3) {
          window.Swal.showValidationMessage('Escribe una nota de al menos 3 caracteres.');
          return false;
        }
        return note;
      },
    }, submit).then(function (result) {
      return !!result.isConfirmed;
    });
  }

  const PAYMENT_METHODS = ['efectivo', 'transferencia', 'tarjeta', 'mixto'];

  function paymentOptions(selected) {
    return PAYMENT_METHODS.map(function (method) {
      return '<option value="' + method + '"' + (method === selected ? ' selected' : '') + '>' +
        App.paymentLabel(method) + '</option>';
    }).join('');
  }

  function localDateTimeValue(date) {
    const pad = function (value) { return String(value).padStart(2, '0'); };
    return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate()) +
      'T' + pad(date.getHours()) + ':' + pad(date.getMinutes());
  }

  function promptPostpone(order, submit) {
    const next = new Date();
    next.setHours(next.getHours() + 24);
    return App.formFire({
      icon: 'question',
      title: 'Posponer entrega',
      html: [
        '<p class="small muted">' + App.escapeHtml(order.device ? order.device.title : 'Orden #' + order.id) + '</p>',
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label for="order-postpone-date">Nueva fecha de entrega</label>',
        '    <input type="datetime-local" id="order-postpone-date" value="' + localDateTimeValue(next) + '">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="order-postpone-note">Nota (opcional)</label>',
        '    <textarea id="order-postpone-note" maxlength="500" placeholder="Motivo del aplazamiento"></textarea>',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Posponer',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const value = el('order-postpone-date').value;
        if (!value) {
          window.Swal.showValidationMessage('Selecciona la nueva fecha de entrega.');
          return false;
        }
        const date = new Date(value);
        if (Number.isNaN(date.getTime()) || date.getTime() <= Date.now()) {
          window.Swal.showValidationMessage('La fecha debe ser posterior a la actual.');
          return false;
        }
        return {
          postponed_until: date.toISOString(),
          note: (el('order-postpone-note').value || '').trim(),
        };
      },
    }, submit).then(function (result) {
      return !!result.isConfirmed;
    });
  }

  function promptReturn(order, submit) {
    const external = !!order.is_external;
    return App.formFire({
      icon: 'question',
      title: external ? 'Entregar equipo de afuera' : 'Devolver equipo',
      html: [
        '<p class="small muted">' + App.escapeHtml(orderTitle(order)) + '</p>',
        external
          ? '<p class="small">El cobro al cliente en efectivo entra al cuadre de caja del día.</p>'
          : '<p class="small">El equipo vuelve al stock y el costo se suma a su precio de compra.</p>',
        '<div class="form-grid">',
        external
          ? [
            '  <div class="form-group">',
            '    <label for="order-return-charge">Cobro al cliente <span class="required">*</span></label>',
            '    <input type="number" id="order-return-charge" min="0" step="100" inputmode="numeric" value="' +
              Number(order.customer_charge || 0) + '">',
            '  </div>',
            '  <div class="form-group">',
            '    <label for="order-return-payment">Forma de pago</label>',
            '    <select id="order-return-payment">' + paymentOptions(order.payment_method) + '</select>',
            '  </div>',
          ].join('')
          : '',
        '  <div class="form-group span-2">',
        '    <label for="order-return-cost">Costo del técnico</label>',
        '    <input type="number" id="order-return-cost" min="0" step="100" value="0">',
        '  </div>',
        '  <div class="span-2">',
        '    <label class="switch-row"><input type="checkbox" id="order-return-cash"><span>Descontar de la caja del día</span></label>',
        '    <p class="form-hint">Apagado, el costo se descuenta del plante.</p>',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="order-return-notes">Notas (opcional)</label>',
        '    <textarea id="order-return-notes" maxlength="2000" placeholder="Trabajo realizado, repuestos, garantía…"></textarea>',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: external ? 'Registrar entrega' : 'Registrar devolución',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const cost = Number(el('order-return-cost').value || 0);
        if (!Number.isFinite(cost) || cost < 0) {
          window.Swal.showValidationMessage('El costo debe ser un valor mayor o igual a cero.');
          return false;
        }
        const payload = {
          cost: cost,
          cost_source: el('order-return-cash').checked ? 'caja' : 'plante',
          notes: (el('order-return-notes').value || '').trim(),
        };
        if (external) {
          const chargeInput = el('order-return-charge');
          const charge = Number(chargeInput.value || 0);
          if (!Number.isFinite(charge) || charge < 0) {
            window.Swal.showValidationMessage('El cobro al cliente debe ser mayor o igual a cero.');
            return false;
          }
          payload.customer_charge = charge;
          payload.payment_method = el('order-return-payment').value;
        }
        return payload;
      },
    }, submit).then(function (result) {
      return !!result.isConfirmed;
    });
  }

  function promptCancel(order, submit) {
    return App.formFire({
      icon: 'warning',
      title: 'Cancelar orden',
      html: '<p class="small muted">' + App.escapeHtml(order.device ? order.device.title : 'Orden #' + order.id) + '</p>' +
        '<p class="small">El equipo volverá al stock y la orden quedará cancelada con el motivo.</p>',
      input: 'textarea',
      inputPlaceholder: 'Motivo de la cancelación (5 a 500 caracteres)',
      inputAttributes: { maxlength: '500', 'aria-label': 'Motivo de la cancelación' },
      showCancelButton: true,
      confirmButtonText: 'Cancelar orden',
      cancelButtonText: 'Volver',
      reverseButtons: true,
      focusCancel: true,
      preConfirm: function (value) {
        const reason = String(value || '').trim();
        if (reason.length < 5) {
          window.Swal.showValidationMessage('Escribe un motivo de al menos 5 caracteres.');
          return false;
        }
        return reason;
      },
    }, submit).then(function (result) {
      return !!result.isConfirmed;
    });
  }

  async function runOrderAction(action, order) {
    if (action === 'invoice') {
      if (order.invoice_path) window.open(order.invoice_path, '_blank', 'noopener');
      return;
    }
    if (action === 'label') {
      const labelParam = order.device_id
        ? ('device=' + encodeURIComponent(order.device_id) + '&order=' + encodeURIComponent(order.id))
        : ('order=' + encodeURIComponent(order.id));
      const printUrl = '/etiquetas?' + labelParam + '&mode=process&auto=1';
      window.open(printUrl, '_blank', 'noopener');
      return;
    }
    const send = function (path) {
      return function (body) {
        return App.api('/api/maintenance/' + order.id + path, { method: 'POST', body: body });
      };
    };
    let saved = false;
    let done = '';
    if (action === 'contact') {
      saved = await promptContact(order, function (note) { return send('/contact')({ note: note }); });
      done = 'Contacto registrado.';
    } else if (action === 'postpone') {
      saved = await promptPostpone(order, send('/postpone'));
      done = 'Entrega pospuesta.';
    } else if (action === 'return') {
      saved = await promptReturn(order, send('/return'));
      done = 'Equipo devuelto al stock.';
    } else if (action === 'cancel') {
      saved = await promptCancel(order, function (reason) { return send('/cancel')({ reason: reason }); });
      done = 'Orden cancelada.';
    }
    if (!saved) return;

    try {
      App.toast(done, 'success');
      await loadAll();
      await openDetail(order.id);
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Nueva orden
  // -----------------------------------------------------------------------
  function deviceOption(device, selectedId) {
    const specs = deviceSpecs(device);
    return '<option value="' + device.id + '"' +
      (Number(device.id) === Number(selectedId) ? ' selected' : '') + '>' +
      App.escapeHtml((device.brand + ' ' + device.model).trim() + ' · ' + device.imei +
        (specs ? ' · ' + specs : '')) +
      '</option>';
  }

  function categoryOptions(categories) {
    if (!categories || !categories.length) {
      return '<option value="">Sin categorías serializadas</option>';
    }
    return '<option value="">Selecciona…</option>' + categories.map(function (category) {
      return '<option value="' + category.id + '">' + App.escapeHtml(category.name) + '</option>';
    }).join('');
  }

  async function openNewOrder(preselectDeviceId, preset) {
    const external = preset || {};
    if (!storeId()) {
      await App.fire({
        icon: 'warning',
        title: 'Selecciona una tienda',
        text: 'Para enviar un equipo a servicio elige primero la tienda de trabajo.',
      });
      return;
    }
    let options;
    try {
      options = await App.api(App.withStoreQuery('/api/maintenance/options'));
    } catch (error) {
      await App.showError(error);
      return;
    }
    local.options = options;
    if (!options.technicians.length) {
      await App.fire({
        icon: 'warning',
        title: 'No hay técnicos',
        text: 'Registra al menos un técnico activo en la pantalla de Técnicos antes de crear una orden.',
        confirmButtonText: 'Ir a Técnicos',
      }).then(function (result) {
        if (result.isConfirmed) window.location.href = '/tecnicos';
      });
      return;
    }
    const hasDevices = options.devices.length > 0;
    const startExternal = !hasDevices || !!external.external;
    const presetImei = String(external.imei || '').trim();

    const technicianOptions = options.technicians.map(function (technician) {
      return '<option value="' + technician.id + '">' +
        App.escapeHtml(technician.name + (technician.phone ? ' · ' + technician.phone : '')) +
        '</option>';
    }).join('');
    const repairOptions = options.repair_types.map(function (repair) {
      return '<option value="' + repair.id + '" data-hours="' + Number(repair.default_hours || 0) + '">' +
        App.escapeHtml(repair.name + ' · ' + Number(repair.default_hours || 0) + ' h') +
        '</option>';
    }).join('');

    const result = await App.formFire({
      title: 'Nuevo mantenimiento',
      html: [
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label class="checkbox-row">',
        '      <input type="checkbox" id="order-external"' + (startExternal ? ' checked' : '') + (hasDevices ? '' : ' disabled') + '>',
        '      <span>El equipo es de afuera (no está en el inventario)</span>',
        '    </label>',
        '    <span class="form-hint">Deja solo los datos mínimos: marca, modelo, color, IMEI o serial y el contacto del cliente.</span>',
        '  </div>',
        '  <div class="form-group span-2" id="order-stock-group"' + (startExternal ? ' hidden' : '') + '>',
        '    <label for="order-device">Equipo en stock <span class="required">*</span></label>',
        '    <select id="order-device">' + options.devices.map(function (device) {
          return deviceOption(device, preselectDeviceId);
        }).join('') + '</select>',
        '  </div>',
        '  <div class="form-grid span-2" id="order-external-fields"' + (startExternal ? '' : ' hidden') + '>',
        '    <div class="form-group">',
        '      <label for="order-external-brand">Marca <span class="required">*</span></label>',
        '      <input type="text" id="order-external-brand" maxlength="80" placeholder="Samsung">',
        '    </div>',
        '    <div class="form-group">',
        '      <label for="order-external-model">Modelo <span class="required">*</span></label>',
        '      <input type="text" id="order-external-model" maxlength="120" placeholder="Galaxy A55">',
        '    </div>',
        '    <div class="form-group">',
        '      <label for="order-external-color">Color</label>',
        '      <input type="text" id="order-external-color" maxlength="60" placeholder="Negro">',
        '    </div>',
        '    <div class="form-group">',
        '      <label for="order-serial-kind">Identificador</label>',
        '      <select id="order-serial-kind">',
        '        <option value="imei">IMEI</option>',
        '        <option value="serial">Serial</option>',
        '        <option value="codigo">Código</option>',
        '      </select>',
        '    </div>',
        '    <div class="form-group span-2">',
        '      <label for="order-external-serial">IMEI o serial <span class="required">*</span></label>',
        '      <div class="input-with-cam">',
        '        <input type="text" id="order-external-serial" maxlength="120" value="' + App.escapeHtml(presetImei) + '">',
        '        <button class="btn-cam-trigger" id="btn-maint-order-serial-cam" type="button" aria-label="Escanear IMEI o serial" title="Escanear con cámara">',
        '          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h4l2-3h4l2 3h4a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/><circle cx="12" cy="13" r="4"/></svg>',
        '        </button>',
        '      </div>',
        '    </div>',
        '    <div class="form-group">',
        '      <label for="order-customer-name">Nombre del cliente <span class="required">*</span></label>',
        '      <input type="text" id="order-customer-name" maxlength="150">',
        '    </div>',
        '    <div class="form-group">',
        '      <label for="order-customer-phone">Teléfono del cliente <span class="required">*</span></label>',
        '      <input type="tel" id="order-customer-phone" maxlength="30">',
        '    </div>',
        '    <div class="form-group span-2">',
        '      <label for="order-customer-document">Documento (opcional)</label>',
        '      <input type="text" id="order-customer-document" maxlength="30">',
        '    </div>',
        '    <div class="form-group span-2">',
        '      <label class="checkbox-row"><input type="checkbox" id="order-warranty"><span>Viene por garantía de una venta previa al sistema</span></label>',
        '    </div>',
        '    <div class="form-grid span-2" id="order-warranty-fields" hidden>',
        '      <div class="form-group span-2">',
        '        <label class="checkbox-row"><input type="checkbox" id="order-add-inventory"><span>Agregar el equipo al inventario de la tienda</span></label>',
        '      </div>',
        '      <div class="form-group">',
        '        <label for="order-category">Categoría</label>',
        '        <select id="order-category">' + categoryOptions(options.categories) + '</select>',
        '      </div>',
        '      <div class="form-group">',
        '        <label for="order-sale-price">Precio de venta sugerido</label>',
        '        <input type="number" id="order-sale-price" min="0" step="1000" value="0">',
        '      </div>',
        '    </div>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="order-technician">Técnico <span class="required">*</span></label>',
        '    <select id="order-technician">' + technicianOptions + '</select>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="order-repair">Tipo de reparación <span class="required">*</span></label>',
        '    <select id="order-repair">' + repairOptions + '</select>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="order-hours">Horas estimadas <span class="required">*</span></label>',
        '    <input type="number" id="order-hours" min="0.01" max="8760" step="0.5" value="' +
          Number((options.repair_types[0] && options.repair_types[0].default_hours) || 24) + '">',
        '    <span class="form-hint">La fecha de vencimiento se calcula desde ahora.</span>',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="order-comment">Comentario de envío</label>',
        '    <textarea id="order-comment" maxlength="2000" placeholder="Falla reportada, accesorios, observaciones…"></textarea>',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="order-notes">Notas internas</label>',
        '    <textarea id="order-notes" maxlength="2000" placeholder="Opcional"></textarea>',
        '  </div>',
        '</div>',
      ].join(''),
      width: 700,
      showCancelButton: true,
      confirmButtonText: 'Enviar a servicio',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const repair = el('order-repair');
        if (repair) {
          repair.addEventListener('change', function () {
            const option = repair.options[repair.selectedIndex];
            const hours = option ? option.getAttribute('data-hours') : null;
            if (hours) el('order-hours').value = hours;
          });
        }
        const external = el('order-external');
        const applyMode = function () {
          const isExternal = !external || external.checked;
          el('order-external-fields').hidden = !isExternal;
          const stock = el('order-stock-group');
          if (stock) stock.hidden = isExternal;
        };
        if (external) external.addEventListener('change', applyMode);
        applyMode();
        if (presetImei && !/^\d{15}$/.test(presetImei)) el('order-serial-kind').value = 'codigo';
        const warranty = el('order-warranty');
        if (warranty) {
          warranty.addEventListener('change', function () {
            el('order-warranty-fields').hidden = !warranty.checked;
          });
        }
        const serialCam = el('btn-maint-order-serial-cam');
        if (serialCam) {
          serialCam.addEventListener('click', function () {
            App.openCameraScanner(function (code) {
              const input = el('order-external-serial');
              if (input) input.value = code;
            }, { title: 'Mantenimiento · Escanear IMEI o serial' }).catch(function (err) {
              console.warn('Camera scanner:', err);
            });
          });
        }
      },
      preConfirm: function () {
        const hours = Number(el('order-hours').value || 0);
        if (!Number.isFinite(hours) || hours <= 0) {
          window.Swal.showValidationMessage('Las horas estimadas deben ser mayores que cero.');
          return false;
        }
        const payload = {
          store_id: storeId(),
          technician_id: Number(el('order-technician').value),
          repair_type_id: Number(el('order-repair').value),
          estimated_hours: hours,
          comment: (el('order-comment').value || '').trim(),
          notes: (el('order-notes').value || '').trim(),
        };
        const externalBox = el('order-external');
        const isExternal = !externalBox || externalBox.checked;
        if (!isExternal) {
          payload.device_id = Number(el('order-device').value);
          return payload;
        }
        const text = function (id) { return (el(id).value || '').trim(); };
        const missing = [];
        if (text('order-external-brand').length < 2) missing.push('la marca');
        if (text('order-external-model').length < 2) missing.push('el modelo');
        if (text('order-external-serial').length < 3) missing.push('el IMEI o serial');
        if (text('order-customer-name').length < 2) missing.push('el nombre del cliente');
        if (text('order-customer-phone').length < 3) missing.push('el teléfono del cliente');
        if (missing.length) {
          window.Swal.showValidationMessage('Faltan datos mínimos: ' + missing.join(', ') + '.');
          return false;
        }
        payload.is_external = true;
        payload.external_brand = text('order-external-brand');
        payload.external_model = text('order-external-model');
        payload.external_color = text('order-external-color');
        payload.serial_kind = el('order-serial-kind').value;
        payload.external_serial = text('order-external-serial');
        payload.customer_name = text('order-customer-name');
        payload.customer_phone = text('order-customer-phone');
        payload.customer_document = text('order-customer-document');
        payload.warranty_intake = el('order-warranty').checked;
        payload.add_to_inventory = payload.warranty_intake && el('order-add-inventory').checked;
        if (payload.add_to_inventory) {
          const categoryId = Number(el('order-category').value || 0);
          if (!categoryId) {
            window.Swal.showValidationMessage('Selecciona la categoría del equipo para agregarlo al inventario.');
            return false;
          }
          payload.category_id = categoryId;
          payload.sale_price = Number(el('order-sale-price').value || 0);
        }
        return payload;
      },
    }, function (value) {
      return App.api('/api/maintenance', { method: 'POST', body: value });
    });

    if (!result.isConfirmed || !result.value) return;

    try {
      const order = result.saved;
      App.toast('Equipo enviado a servicio.', 'success');
      await loadAll();

      // Auto-impresión de etiqueta de servicio
      const printParam = order.device_id
        ? ('device=' + encodeURIComponent(order.device_id) + '&order=' + encodeURIComponent(order.id))
        : ('order=' + encodeURIComponent(order.id));
      const printUrl = '/etiquetas?' + printParam + '&mode=process&auto=1';
      const win = window.open(printUrl, '_blank');
      if (!win) {
        App.toast('Ventana emergente bloqueada por el navegador. Usa el botón "Etiqueta" para imprimir.', 'warning');
      }

      await openDetail(order.id);
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Eventos y arranque
  // -----------------------------------------------------------------------
  function bindEvents() {
    el('btn-maintenance-refresh').addEventListener('click', function () {
      loadAll();
    });
    el('btn-new-maintenance').addEventListener('click', function () {
      openNewOrder();
    });
    el('btn-pending-refresh').addEventListener('click', function () {
      loadPending();
    });
    el('maintenance-search').addEventListener('input', App.debounce(loadOrders, 350));
    const maintSearchCam = el('btn-maint-search-cam');
    if (maintSearchCam) {
      maintSearchCam.addEventListener('click', function () {
        App.openCameraScanner(function (code) {
          const input = el('maintenance-search');
          if (input) {
            input.value = code;
            loadOrders();
          }
        }, { title: 'Mantenimiento · Buscar orden por código' }).catch(function (err) {
          console.warn('Camera scanner:', err);
        });
      });
    }
    ['maintenance-status', 'maintenance-origin', 'maintenance-overdue'].forEach(function (id) {
      el(id).addEventListener('change', loadOrders);
    });
    el('btn-maintenance-clear').addEventListener('click', function () {
      el('maintenance-search').value = '';
      el('maintenance-status').value = '';
      el('maintenance-origin').value = '';
      el('maintenance-overdue').value = '';
      loadOrders();
    });
    el('pending-repairs-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-pending-action]');
      if (!button) return;
      const id = Number(button.getAttribute('data-id'));
      const device = local.pending.find(function (item) { return item.id === id; });
      if (!device) return;
      if (button.getAttribute('data-pending-action') === 'service') {
        openNewOrder(id);
      } else {
        resolvePending(device);
      }
    });
    el('maintenance-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const id = Number(button.getAttribute('data-id'));
      const order = local.orders.find(function (item) { return item.id === id; });
      if (!order) return;
      const action = button.getAttribute('data-action');
      if (action === 'view') openDetail(id);
      else runOrderAction(action, order);
    });
  }

  function openFromQuery() {
    const params = new URLSearchParams(window.location.search);
    const id = Number(params.get('order'));
    if (id) {
      openDetail(id);
      return;
    }
    if (params.get('nuevo') === '1') {
      openNewOrder(null, { external: true, imei: (params.get('imei') || '').trim() });
    }
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('maintenance'))) return;

    try {
      await App.initStorePicker('page-store', function () {
        loadAll();
      }, { allowAll: false });
      bindEvents();
      await loadAll();
      openFromQuery();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
