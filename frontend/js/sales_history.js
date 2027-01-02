/* Historial de ventas: filtros, detalle, comprobante y anulación */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = { sales: [], loading: false };

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const node = el(id);
    if (node) node.textContent = value;
  }

  function isoDate(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return year + '-' + month + '-' + day;
  }

  function setDefaultDates() {
    const today = new Date();
    if (!App.isAdmin()) {
      const todayStr = isoDate(today);
      if (el('history-from')) el('history-from').value = todayStr;
      if (el('history-to')) el('history-to').value = todayStr;
      return;
    }
    const from = new Date();
    from.setDate(from.getDate() - 29);
    if (el('history-from')) el('history-from').value = isoDate(from);
    if (el('history-to')) el('history-to').value = isoDate(today);
  }

  function statusBadge(status) {
    const css = status === 'anulada' ? 'badge-danger' : 'badge-active';
    return '<span class="badge ' + css + '">' + App.escapeHtml(App.saleStatusLabel(status)) + '</span>';
  }

  function buildQuery() {
    const params = [];
    if (App.currentStoreId()) params.push('store_id=' + App.currentStoreId());
    const search = (el('history-search').value || '').trim();
    if (search) params.push('search=' + encodeURIComponent(search));
    const status = el('history-status').value;
    if (status) params.push('status=' + encodeURIComponent(status));
    const payment = el('history-payment').value;
    if (payment) params.push('payment_method=' + encodeURIComponent(payment));
    if (!App.isAdmin()) {
      const today = isoDate(new Date());
      params.push('date_from=' + encodeURIComponent(today));
      params.push('date_to=' + encodeURIComponent(today));
    } else {
      const from = el('history-from') ? el('history-from').value : '';
      if (from) params.push('date_from=' + encodeURIComponent(from));
      const to = el('history-to') ? el('history-to').value : '';
      if (to) params.push('date_to=' + encodeURIComponent(to));
    }
    return '/api/sales' + (params.length ? '?' + params.join('&') : '');
  }

  function renderStats() {
    const completed = local.sales.filter(function (sale) {
      return sale.status === 'completada';
    });
    const cancelled = local.sales.filter(function (sale) {
      return sale.status === 'anulada';
    });
    const total = completed.reduce(function (sum, sale) {
      return sum + Number(sale.total || 0);
    }, 0);
    setText('stat-sales-count', String(local.sales.length));
    setText('stat-sales-total', App.formatMoney(total));
    setText('stat-sales-average', App.formatMoney(completed.length ? total / completed.length : 0));
    setText('stat-sales-cancelled', String(cancelled.length));
    setText('sales-count', local.sales.length + (local.sales.length === 1 ? ' venta' : ' ventas'));
  }

  function renderSales() {
    const tbody = el('sales-tbody');
    if (!tbody) return;
    renderStats();
    if (!local.sales.length) {
      tbody.innerHTML = '<tr><td colspan="9" class="empty-state"><strong>Sin ventas</strong>Ajusta los filtros o registra una venta nueva.</td></tr>';
      return;
    }
    tbody.innerHTML = local.sales.map(function (sale) {
      const person = sale.person;
      const deviceCount = Number(sale.device_count || 0);
      const items = Number(sale.item_count || 0) +
        (deviceCount ? ' <span class="cell-muted">(' + deviceCount + ' equipo(s))</span>' : '');
      const canCancel = sale.status === 'completada' && App.can('sales_cancel');
      return [
        '<tr>',
        '<td><strong class="mono">' + App.escapeHtml(sale.receipt_number) + '</strong>' +
          '<br><span class="cell-muted">#' + sale.id + '</span>' +
          (sale.talonario_number
            ? '<br><span class="cell-muted">Tal. ' + App.escapeHtml(sale.talonario_number) + '</span>'
            : '') + '</td>',
        '<td class="cell-nowrap">' + App.escapeHtml(App.formatDateTime(sale.created_at)) + '</td>',
        '<td><strong>' + App.escapeHtml(person ? person.full_name : 'Sin cliente') + '</strong>' +
          (person ? '<br><span class="cell-muted">' + App.escapeHtml(person.document_number) + '</span>' : '') + '</td>',
        '<td class="text-right">' + items + '</td>',
        '<td class="text-right"><strong>' + App.formatMoney(sale.total) + '</strong></td>',
        '<td>' + App.escapeHtml(App.paymentLabel(sale.payment_method)) + '</td>',
        '<td>' + statusBadge(sale.status) + '</td>',
        '<td class="cell-nowrap">' + App.escapeHtml(sale.store_name || '—') + '</td>',
        '<td><div class="table-actions">' +
          '<button class="btn btn-ghost btn-sm" type="button" data-action="view" data-id="' + sale.id + '">Ver</button>' +
          '<a class="btn btn-ghost btn-sm" href="' + App.escapeHtml(sale.receipt_path) +
            '" target="_blank" rel="noopener">Ticket</a>' +
          '<a class="btn btn-ghost btn-sm" href="' + App.escapeHtml(sale.invoice_path) +
            '">PDF</a>' +
          (canCancel
            ? '<button class="btn btn-danger btn-sm" type="button" data-action="cancel" data-id="' + sale.id + '">Anular</button>'
            : '') +
        '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function loadSales() {
    if (local.loading) return;
    local.loading = true;
    try {
      local.sales = await App.api(buildQuery());
      renderSales();
    } finally {
      local.loading = false;
    }
  }

  function detailRow(label, value) {
    return '<div class="row-between"><span class="muted small">' + App.escapeHtml(label) +
      '</span><strong>' + value + '</strong></div>';
  }

  function saleDetail(sale) {
    const items = (sale.items || []).map(function (item) {
      return '<tr>' +
        '<td><strong>' + App.escapeHtml(item.description) + '</strong>' +
          (item.imei ? '<br><span class="cell-muted mono">' + App.escapeHtml((item.serial_label || 'IMEI') + ' ' + item.imei) + '</span>' : '') +
          (!item.imei && item.sku ? '<br><span class="cell-muted mono">' + App.escapeHtml(item.sku) + '</span>' : '') +
          (item.is_gift ? '<br><span class="badge badge-success">Obsequio ($ 0 al cliente)</span><span class="cell-muted small"> · Valor interno: ' + App.formatMoney(item.gift_value) + '</span>' : '') +
          (item.gift_deduction > 0 ? '<br><span class="badge badge-info small">Deducción por obsequio: −' + App.formatMoney(item.gift_deduction) + '</span>' : '') +
        '</td>' +
        '<td class="text-right">' + Number(item.quantity || 0) + '</td>' +
        '<td class="text-right">' + App.formatMoney(item.unit_price) + '</td>' +
        '<td class="text-right">' + App.formatMoney(item.discount) + '</td>' +
        '<td class="text-right">' + App.formatMoney(item.line_total) + '</td>' +
        '</tr>';
    }).join('');

    let paymentDetail = App.paymentLabel(sale.payment_method);
    const breakdown = sale.payment_breakdown || {};
    const parts = Object.keys(breakdown).map(function (key) {
      return App.paymentLabel(key) + ': ' + App.formatMoney(breakdown[key]);
    });
    if (parts.length) paymentDetail += '<br><span class="cell-muted small">' + parts.join(' · ') + '</span>';

    const cancelInfo = sale.status === 'anulada'
      ? [
        '<div class="notice notice-warning mt-2">',
        '<strong>Venta anulada</strong>',
        '<p class="small">Motivo: ' + App.escapeHtml(sale.cancellation_reason || '—') + '</p>',
        '<p class="small muted">' + App.escapeHtml(sale.cancelled_by_name || '—') + ' · ' +
          App.escapeHtml(App.formatDateTime(sale.cancelled_at)) + '</p>',
        '</div>',
      ].join('')
      : '';

    return [
      '<div class="stack">',
      '<div class="row-between">',
      '<div><span class="stat-label">Comprobante</span><p class="mono doc-number">' +
        App.escapeHtml(sale.receipt_number) + '</p></div>',
      statusBadge(sale.status),
      '</div>',
      detailRow('Fecha', App.escapeHtml(App.formatDateTime(sale.created_at))),
      detailRow('Talonario', App.escapeHtml(sale.talonario_number || '—')),
      detailRow('Tienda', App.escapeHtml(sale.store_name || '—')),
      detailRow('Vendedor', App.escapeHtml(sale.user_name || '—')),
      detailRow('Cliente', App.escapeHtml(sale.person ? sale.person.full_name : 'Sin cliente')),
      detailRow('Documento', App.escapeHtml(sale.person ? sale.person.document_number : '—')),
      detailRow('Pago', paymentDetail),
      sale.notes ? '<div><span class="muted small">Notas</span><p>' + App.escapeHtml(sale.notes) + '</p></div>' : '',
      '<div class="table-wrap"><table><thead><tr>' +
        '<th>Ítem</th><th class="text-right">Cant.</th><th class="text-right">Precio</th>' +
        '<th class="text-right">Desc.</th><th class="text-right">Total</th>' +
        '</tr></thead><tbody>' +
        (items || '<tr><td colspan="5" class="empty-state">Sin ítems</td></tr>') +
        '</tbody></table></div>',
      '<div class="cart-totals">' +
        detailRow('Subtotal', App.formatMoney(sale.subtotal)) +
        detailRow('Descuento', App.formatMoney(sale.discount)) +
        (sale.gift_total > 0 ? detailRow('Obsequios (sin costo)', App.formatMoney(sale.gift_total)) : '') +
        (sale.trade_in_total > 0 ? detailRow('Retoma recibida', App.formatMoney(sale.trade_in_total)) : '') +
        (sale.deposit_total > 0 ? detailRow('Abono de apartado', App.formatMoney(sale.deposit_total)) : '') +
        '<div class="row-between cart-total-row"><span>Total</span><strong>' +
          App.formatMoney(sale.total) + '</strong></div>' +
        (sale.debt_pending_total > 0
          ? detailRow('Deuda pendiente', App.formatMoney(sale.debt_pending_total)) +
            detailRow('Ingresa a caja', App.formatMoney(Number(sale.total || 0) - Number(sale.debt_pending_total || 0) - Number(sale.trade_in_total || 0) - Number(sale.deposit_total || 0)))
          : '') +
      '</div>',
      cancelInfo,
      '</div>',
    ].join('');
  }

  async function viewSale(id) {
    try {
      const sale = await App.api('/api/sales/' + id);
      const result = await App.fire({
        title: 'Venta ' + sale.receipt_number,
        html: saleDetail(sale),
        width: 760,
        showCancelButton: true,
        showDenyButton: true,
        confirmButtonText: 'Ticket térmico',
        denyButtonText: 'Factura PDF',
        cancelButtonText: 'Cerrar',
        reverseButtons: true,
      });
      if (result.isConfirmed) {
        window.open(sale.receipt_path + '?auto=1', '_blank', 'noopener');
      } else if (result.isDenied && sale.invoice_path) {
        const link = document.createElement('a');
        link.href = sale.invoice_path;
        link.rel = 'noopener';
        document.body.appendChild(link);
        link.click();
        link.remove();
      }
    } catch (error) {
      await App.showError(error);
    }
  }

  function cancelSale(id) {
    const sale = local.sales.find(function (item) { return item.id === Number(id); });
    if (!sale) return;
    App.formFire({
      icon: 'warning',
      title: 'Anular venta',
      html: '<p>Comprobante <strong>' + App.escapeHtml(sale.receipt_number) + '</strong> por ' +
        '<strong>' + App.formatMoney(sale.total) + '</strong>.</p>' +
        '<p class="small muted">Se devuelven los equipos al stock, se repone el inventario y se registra un egreso de caja si hubo efectivo.</p>',
      input: 'textarea',
      inputPlaceholder: 'Motivo de la anulación (5 a 500 caracteres)',
      inputAttributes: { maxlength: '500', 'aria-label': 'Motivo de la anulación' },
      showCancelButton: true,
      confirmButtonText: 'Anular venta',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusCancel: true,
      preConfirm: function (value) {
        const reason = String(value || '').trim();
        if (reason.length < 5) {
          window.Swal.showValidationMessage('Escribe un motivo de al menos 5 caracteres.');
          return false;
        }
        if (reason.length > 500) {
          window.Swal.showValidationMessage('El motivo no puede superar 500 caracteres.');
          return false;
        }
        return reason;
      },
    }, function (value) {
      return App.api('/api/sales/' + sale.id + '/cancel', {
        method: 'POST',
        body: { reason: value },
      });
    }).then(async function (result) {
      if (!result.isConfirmed) return;
      try {
        await loadSales();
        App.toast('Venta anulada y stock restaurado.', 'success');
      } catch (error) {
        App.closeLoading();
        await App.showError(error);
      }
    });
  }

  function bindEvents() {
    el('btn-history-refresh').addEventListener('click', function () {
      loadSales().catch(App.showError);
    });
    const historyCamBtn = el('btn-history-search-cam');
    if (historyCamBtn) {
      historyCamBtn.addEventListener('click', function () {
        App.openCameraScanner(function (code) {
          const input = el('history-search');
          if (input) {
            input.value = code;
            loadSales().catch(App.showError);
          }
        }, { title: 'Historial · Buscar venta por IMEI o código' }).catch(function (err) {
          console.warn('Camera scanner:', err);
        });
      });
    }
    el('history-search').addEventListener('input', App.debounce(function () {
      loadSales().catch(App.showError);
    }, 350));
    ['history-status', 'history-payment', 'history-from', 'history-to'].forEach(function (id) {
      el(id).addEventListener('change', function () {
        loadSales().catch(App.showError);
      });
    });
    el('btn-history-clear').addEventListener('click', function () {
      el('history-search').value = '';
      el('history-status').value = '';
      el('history-payment').value = '';
      if (App.isAdmin()) {
        if (el('history-from')) el('history-from').value = '';
        if (el('history-to')) el('history-to').value = '';
      } else {
        const todayStr = isoDate(new Date());
        if (el('history-from')) el('history-from').value = todayStr;
        if (el('history-to')) el('history-to').value = todayStr;
      }
      loadSales().catch(App.showError);
    });
    el('sales-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const id = Number(button.getAttribute('data-id'));
      if (button.getAttribute('data-action') === 'view') viewSale(id);
      else if (button.getAttribute('data-action') === 'cancel') cancelSale(id);
    });
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('sales'))) return;

    if (!App.isAdmin()) {
      const subtitle = document.querySelector('.page-head p');
      if (subtitle) {
        subtitle.textContent = 'Ventas del día actual en tu tienda.';
      }
      const hints = document.querySelectorAll('.stat-card .stat-hint');
      if (hints.length >= 4) {
        hints[0].textContent = 'Ventas de hoy';
        hints[1].textContent = 'Total vendido hoy';
        hints[2].textContent = 'Promedio de hoy';
        hints[3].textContent = 'Anuladas hoy';
      }
    }

    try {
      await App.initStorePicker('page-store', function () {
        loadSales().catch(App.showError);
      });
      setDefaultDates();
      bindEvents();
      await loadSales();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
