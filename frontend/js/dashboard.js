/* Dashboard: indicadores del negocio, tendencia, operación y caja. */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = { data: null, loading: false };

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const node = el(id);
    if (node) node.textContent = value;
  }

  function money(value) {
    return App.formatMoney(value || 0);
  }

  function number(value) {
    return new Intl.NumberFormat('es-CO').format(Number(value || 0));
  }

  function empty(message) {
    return '<p class="empty-state">' + App.escapeHtml(message) + '</p>';
  }

  function trendChart(items) {
    const container = el('trend-chart');
    if (!container) return;
    if (!items || !items.length) {
      container.innerHTML = empty('Sin ventas en el periodo.');
      return;
    }
    const max = Math.max.apply(null, items.map(function (item) {
      return Number(item.total || 0);
    }));
    container.innerHTML = items.map(function (item) {
      const total = Number(item.total || 0);
      const height = max > 0 ? Math.max(3, Math.round((total / max) * 100)) : 3;
      const title = item.label + ': ' + money(total) + ' · ' + number(item.count) + ' ventas';
      return [
        '<div class="chart-bar-item" title="' + App.escapeHtml(title) + '">',
        '  <span class="chart-bar-value">' + App.escapeHtml(money(total)) + '</span>',
        '  <div class="chart-bar-track">',
        '    <div class="chart-bar-fill" style="height:' + height + '%"></div>',
        '  </div>',
        '  <span class="chart-bar-label">' + App.escapeHtml(item.label) + '</span>',
        '</div>',
      ].join('');
    }).join('');
  }

  function barList(items) {
    const container = el('payment-list');
    if (!container) return;
    if (!items || !items.length) {
      container.innerHTML = empty('Sin ventas registradas este mes.');
      return;
    }
    const max = Math.max.apply(null, items.map(function (item) {
      return Number(item.total || 0);
    }));
    container.innerHTML = items.map(function (item) {
      const total = Number(item.total || 0);
      const width = max > 0 ? Math.max(2, Math.round((total / max) * 100)) : 2;
      return [
        '<div class="bar-list-row">',
        '  <div class="bar-list-head">',
        '    <span class="bar-list-label">' + App.escapeHtml(item.label || item.method) + '</span>',
        '    <span class="bar-list-value">' + App.escapeHtml(money(total)) + ' · ' + number(item.count) + '</span>',
        '  </div>',
        '  <div class="bar-list-track"><div class="bar-list-fill" style="width:' + width + '%"></div></div>',
        '</div>',
      ].join('');
    }).join('');
  }

  function renderTopProducts(items) {
    const container = el('top-products');
    if (!container) return;
    if (!items || !items.length) {
      container.innerHTML = empty('Aún no hay productos vendidos este mes.');
      return;
    }
    container.innerHTML = items.map(function (item, index) {
      return [
        '<div class="data-row">',
        '  <span class="rank-badge">' + (index + 1) + '</span>',
        '  <div class="data-row-main">',
        '    <strong>' + App.escapeHtml(item.description) + '</strong>',
        '    <span class="muted xs">' + number(item.quantity) + ' unidades</span>',
        '  </div>',
        '  <span class="data-row-value">' + App.escapeHtml(money(item.total)) + '</span>',
        '</div>',
      ].join('');
    }).join('');
  }

  function renderRecentSales(items) {
    const container = el('recent-sales');
    if (!container) return;
    if (!App.isAdmin()) {
      const card = container.closest('.card');
      if (card) {
        const h2 = card.querySelector('h2');
        const p = card.querySelector('p');
        if (h2) h2.textContent = 'Ventas de hoy';
        if (p) p.textContent = 'Comprobantes del día';
      }
    }
    if (!items || !items.length) {
      container.innerHTML = empty(App.isAdmin() ? 'Sin ventas recientes.' : 'Sin ventas registradas hoy.');
      return;
    }
    container.innerHTML = items.map(function (sale) {
      const meta = [sale.store_name, sale.user_name].filter(Boolean).join(' · ');
      return [
        '<div class="data-row">',
        '  <div class="data-row-main">',
        '    <strong>' + App.escapeHtml(sale.receipt_number || 'Venta #' + sale.id) + '</strong>',
        '    <span class="muted xs">' + App.escapeHtml(meta || '—') + '</span>',
        '  </div>',
        '  <div class="data-row-side">',
        '    <span class="data-row-value">' + App.escapeHtml(money(sale.total)) + '</span>',
        '    <span class="muted xs">' + App.escapeHtml(App.formatDateTime(sale.created_at)) + ' · ' + App.escapeHtml(App.paymentLabel(sale.payment_method)) + '</span>',
        '  </div>',
        '</div>',
      ].join('');
    }).join('');
  }

  function renderLowStock(items) {
    const container = el('low-stock-list');
    if (!container) return;
    setText('low-stock-count', number((items || []).length));
    if (!items || !items.length) {
      container.innerHTML = empty('Todo el inventario está por encima del mínimo.');
      return;
    }
    container.innerHTML = items.map(function (item) {
      return [
        '<div class="data-row">',
        '  <div class="data-row-main">',
        '    <strong>' + App.escapeHtml(item.product_name) + '</strong>',
        '    <span class="muted xs">' + App.escapeHtml(item.store_name) + ' · SKU ' + App.escapeHtml(item.sku) + '</span>',
        '  </div>',
        '  <div class="data-row-side">',
        '    <span class="badge badge-warning">' + number(item.quantity) + ' / ' + number(item.min_quantity) + '</span>',
        '    <span class="muted xs">Cantidad / mínimo</span>',
        '  </div>',
        '</div>',
      ].join('');
    }).join('');
  }

  function renderCash(cash) {
    const status = el('cash-status');
    if (!status) return;
    status.className = 'badge';
    if (!cash) {
      status.textContent = 'Sin tienda';
      setText('cash-store-label', 'Selecciona una tienda para ver su caja');
      setText('cash-opening', '—');
      setText('cash-expected', '—');
      setText('cash-difference', '—');
      return;
    }
    const labels = { abierta: 'Abierta', cerrada: 'Cerrada', sin_apertura: 'Sin apertura' };
    status.textContent = labels[cash.status] || cash.status || '—';
    if (cash.status === 'abierta') status.classList.add('badge-active');
    else if (cash.status === 'cerrada') status.classList.add('badge-inactive');
    else status.classList.add('badge-warning');
    setText('cash-store-label', cash.is_open ? 'Caja abierta hoy' : 'Estado de la caja');
    setText('cash-opening', money(cash.opening_amount));
    setText('cash-expected', money(cash.expected_cash));
    setText('cash-difference', cash.difference == null ? '—' : money(cash.difference));
    const difference = el('cash-difference');
    if (difference) {
      difference.classList.toggle('text-danger', Number(cash.difference) < 0);
      difference.classList.toggle('text-success', Number(cash.difference) > 0);
    }
  }

  function render(data) {
    local.data = data;
    setText('dashboard-scope', 'Alcance: ' + (data.scope_label || 'Todas las tiendas'));

    setText('kpi-today-total', money(data.sales.today_total));
    setText('kpi-today-count', number(data.sales.today_count) + ' ventas · ' + money(data.sales.today_cash) + ' en efectivo');
    setText('kpi-month-total', money(data.sales.month_total));
    setText('kpi-month-count', number(data.sales.month_count) + ' ventas completadas');
    setText('kpi-ticket', money(data.sales.average_ticket));
    setText('kpi-month-cash', money(data.sales.month_cash));
    setText('kpi-cancelled', number(data.sales.cancelled_month) + ' ventas anuladas este mes');
    setText('kpi-profit', data.sales.profit == null ? '—' : money(data.sales.profit));
    setText('kpi-cost', data.sales.cost == null ? 'Solo administradores' : 'Costo estimado: ' + money(data.sales.cost));

    trendChart(data.trend);
    const trendTotal = (data.trend || []).reduce(function (sum, item) {
      return sum + Number(item.total || 0);
    }, 0);
    setText('trend-total', money(trendTotal));
    barList(data.payment_methods);

    setText('inv-devices', number(data.inventory.devices_in_stock));
    setText('inv-service', number(data.inventory.devices_in_service));
    setText('inv-loaned', number(data.inventory.devices_loaned));
    setText('inv-products', number(data.inventory.products_units));
    setText('inv-low', number(data.inventory.low_stock));
    setText('inv-cost', data.inventory.cost == null ? '—' : money(data.inventory.cost));
    setText('inv-value', data.inventory.value == null ? '—' : money(data.inventory.value));

    setText('op-maintenance', number(data.maintenance.active));
    setText('op-maintenance-overdue', number(data.maintenance.overdue));
    setText('op-loans', number(data.loans.active));
    setText('op-loans-overdue', number(data.loans.overdue));
    setText('op-alerts', number(data.alerts.total));

    renderCash(data.cash);
    renderTopProducts(data.top_products);
    renderRecentSales(data.recent_sales);
    renderLowStock(data.low_stock);
  }

  function query() {
    const params = [];
    const storeId = App.currentStoreId();
    if (storeId) params.push('store_id=' + encodeURIComponent(storeId));
    const days = el('dashboard-days') ? el('dashboard-days').value : '7';
    params.push('days=' + encodeURIComponent(days || '7'));
    return '/api/dashboard' + (params.length ? '?' + params.join('&') : '');
  }

  async function load() {
    if (local.loading) return;
    local.loading = true;
    const button = el('btn-dashboard-refresh');
    if (button) button.disabled = true;
    try {
      const data = await App.api(query());
      render(data);
    } catch (error) {
      await App.showError(error);
    } finally {
      local.loading = false;
      if (button) button.disabled = false;
    }
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('dashboard'))) return;

    try {
      await App.initStorePicker('page-store', function () {
        load().catch(App.showError);
      }, { allowAll: true });
      const days = el('dashboard-days');
      if (days) days.addEventListener('change', function () { load().catch(App.showError); });
      const refresh = el('btn-dashboard-refresh');
      if (refresh) refresh.addEventListener('click', function () { load().catch(App.showError); });
      await load();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
