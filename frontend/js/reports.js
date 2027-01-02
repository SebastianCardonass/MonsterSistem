/* Reportes: cierre del día, resumen por tipo, tabla y exportación CSV/Excel. */
(function (window, document) {
  'use strict';

  const App = window.App;
  const REPORTS = ['sales', 'cash', 'personal', 'inventory', 'purchases', 'maintenance', 'loans'];

  // Las cuatro cifras que responden la pregunta de cada reporte. El resto va en "Más cifras".
  const MAIN_FIGURES = {
    sales: ['total', 'profit', 'sales_count', 'average_ticket'],
    cash: ['sales_total', 'expected_total', 'counted_total', 'difference_total'],
    inventory: ['devices_in_stock', 'products_units', 'inventory_cost', 'inventory_value'],
    purchases: ['total', 'purchases_count', 'used_count', 'merchandise_count'],
    maintenance: ['orders', 'active', 'overdue', 'cost'],
    loans: ['loans', 'active', 'pending_total', 'paid_total'],
  };
  const PAYMENT_FIGURES = ['cash', 'transfer', 'card', 'trade_in_total', 'deposit_total'];
  // Columnas de la tabla por día que solo ocupan espacio cuando todo está en cero.
  const OPTIONAL_COLUMNS = ['discount', 'gift_total', 'debt_pending_total', 'mixed', 'trade_in_total', 'deposit_total', 'cancelled_count', 'cancelled_total'];

  let report = 'sales';
  // Cada carga lleva un número: una respuesta vieja no pisa a la más reciente.
  let reportRequest = 0;
  let closingRequest = 0;
  let closingToday = null;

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

  function plural(count, one, many) {
    return number(count) + ' ' + (Number(count) === 1 ? one : many);
  }

  function isMoneyFormat(format) {
    return format === 'money' || format === 'currency';
  }

  function formatValue(value, format) {
    if (value === null || value === undefined || value === '') return '—';
    if (isMoneyFormat(format)) return money(value);
    if (format === 'number') return number(value);
    if (format === 'boolean') return value ? 'Sí' : 'No';
    if (format === 'date') {
      const text = String(value);
      if (text.length === 10) return App.formatDateTime(text + 'T12:00:00Z', true);
      return App.formatDateTime(text);
    }
    return String(value);
  }

  // ---------------------------------------------------------------------------
  // Fechas (siempre AAAA-MM-DD en la hora de la tienda)
  // ---------------------------------------------------------------------------
  function todayValue() {
    const options = { year: 'numeric', month: '2-digit', day: '2-digit' };
    try {
      return new Intl.DateTimeFormat('en-CA', Object.assign({
        timeZone: App.state.config.timezone || 'America/Bogota',
      }, options)).format(new Date());
    } catch (error) {
      return new Intl.DateTimeFormat('en-CA', options).format(new Date());
    }
  }

  function addDays(value, days) {
    const date = new Date(value + 'T12:00:00Z');
    date.setUTCDate(date.getUTCDate() + days);
    return date.toISOString().slice(0, 10);
  }

  function presetRange(name) {
    const today = todayValue();
    const monthStart = today.slice(0, 8) + '01';
    if (name === 'today') return { from: today, to: today };
    if (name === 'yesterday') return { from: addDays(today, -1), to: addDays(today, -1) };
    if (name === 'week') return { from: addDays(today, -6), to: today };
    if (name === 'last-month') {
      const end = addDays(monthStart, -1);
      return { from: end.slice(0, 8) + '01', to: end };
    }
    return { from: monthStart, to: today };
  }

  function syncPresets() {
    const from = el('report-from').value;
    const to = el('report-to').value;
    let found = false;
    document.querySelectorAll('[data-preset]').forEach(function (button) {
      const range = presetRange(button.getAttribute('data-preset'));
      const match = !found && range.from === from && range.to === to;
      if (match) found = true;
      button.setAttribute('aria-pressed', match ? 'true' : 'false');
    });
  }

  function setRange(range) {
    el('report-from').value = range.from;
    el('report-to').value = range.to;
    syncPresets();
  }

  function validDate(value) {
    // Mientras se escribe el año, el campo pasa por fechas como 0002-01-01.
    return /^\d{4}-\d{2}-\d{2}$/.test(value) && value >= '2000-01-01';
  }

  // ---------------------------------------------------------------------------
  // Cierre del día
  // ---------------------------------------------------------------------------
  function closingFigure(label, value, cls) {
    return '<div><dt>' + label + '</dt><dd' + (cls ? ' class="' + cls + '"' : '') + '>' + App.escapeHtml(value) + '</dd></div>';
  }

  function renderClosing(data) {
    closingToday = data.today;
    const input = el('closing-date');
    input.max = data.today;
    input.value = data.business_date;
    const closed = data.stores.filter(function (row) { return row.status === 'cerrada'; }).length;
    let hint = 'Cuando cierres la caja, aquí sale el botón para descargarlo.';
    if (!data.stores.length) hint = 'No hay tiendas activas.';
    else if (closed === data.stores.length) hint = data.stores.length > 1 ? 'Todas las cajas están cerradas.' : 'La caja está cerrada y el documento está listo.';
    else if (!data.is_today) hint = 'En esta fecha ' + (data.stores.length > 1 ? 'hay cajas sin cerrar.' : 'no se cerró la caja.');
    setText('closing-hint', hint);

    const labels = {
      cerrada: ['Cerrada', 'badge-active'],
      reabierta: ['Reabierta', 'badge-warning'],
      abierta: ['Abierta', 'badge-warning'],
      sin_apertura: ['Sin abrir', 'badge-inactive'],
    };
    const messages = {
      reabierta: 'La caja se reabrió. Ciérrala otra vez para descargar el cierre.',
      abierta: 'La caja todavía no se ha cerrado.',
      sin_apertura: 'La caja no se abrió en esta fecha.',
    };
    el('closing-rows').innerHTML = data.stores.map(function (row) {
      const label = labels[row.status];
      const isClosed = row.status === 'cerrada';
      const difference = Number(row.difference || 0);
      const body = isClosed
        ? '<dl class="closing-figures">' +
            closingFigure('Vendido', money(row.sales_total)) +
            closingFigure('Efectivo contado', money(row.counted_cash)) +
            closingFigure(
              difference < 0 ? 'Faltante' : difference > 0 ? 'Sobrante' : 'Diferencia',
              difference === 0 ? 'Cuadró' : money(Math.abs(difference)),
              difference < 0 ? 'text-danger' : ''
            ) +
          '</dl>'
        : '<p class="closing-message">' + messages[row.status] + '</p>';
      const action = isClosed
        ? '<button class="btn btn-primary" type="button" data-closing-download="' + row.store_id + '">Descargar cierre</button>'
        : '<a class="btn btn-ghost" href="/caja?date=' + encodeURIComponent(data.business_date) + '" data-closing-store="' + row.store_id + '">Ir a Caja</a>';
      return '<div class="closing-row">' +
        '<div class="closing-store"><strong>' + App.escapeHtml(row.store_name) + '</strong>' +
        '<span class="badge ' + label[1] + '">' + label[0] + '</span></div>' +
        body + action + '</div>';
    }).join('');
  }

  async function loadClosing() {
    const request = ++closingRequest;
    const params = [];
    if (App.currentStoreId()) params.push('store_id=' + encodeURIComponent(App.currentStoreId()));
    const date = el('closing-date').value;
    if (validDate(date)) params.push('business_date=' + encodeURIComponent(date));
    try {
      const data = await App.api('/api/cash/daily-closings' + (params.length ? '?' + params.join('&') : ''));
      if (request === closingRequest) renderClosing(data);
    } catch (error) {
      if (request !== closingRequest) return;
      setText('closing-hint', 'No se pudo consultar la caja. ' + (error.message || ''));
      el('closing-rows').innerHTML = '';
    }
  }

  function onClosingClick(event) {
    const button = event.target.closest('[data-closing-download]');
    if (button) {
      const date = el('closing-date').value;
      App.download(
        '/api/cash/closing.pdf?store_id=' + encodeURIComponent(button.getAttribute('data-closing-download')) +
          '&business_date=' + encodeURIComponent(date),
        'Cierre-' + date + '.pdf'
      );
      return;
    }
    // Caja abre en la tienda activa: se deja lista la de esta fila.
    const link = event.target.closest('[data-closing-store]');
    if (link && App.isSuper()) App.setStoreId(link.getAttribute('data-closing-store'));
  }

  // ---------------------------------------------------------------------------
  // Resumen y tabla
  // ---------------------------------------------------------------------------
  function renderSummary(summary, hasData) {
    const byKey = {};
    summary.forEach(function (item) { byKey[item.key] = item; });
    const main = MAIN_FIGURES[report];

    el('report-summary').innerHTML = main.map(function (key) {
      const item = byKey[key];
      if (!item) return '';
      const cls = isMoneyFormat(item.format) && Number(item.value) < 0 ? ' text-danger' : '';
      return '<article class="stat-card">' +
        '<span class="stat-label">' + App.escapeHtml(item.label) + '</span>' +
        '<strong class="stat-value' + cls + '">' + App.escapeHtml(formatValue(item.value, item.format)) + '</strong>' +
        '</article>';
    }).join('');

    const rest = summary.filter(function (item) {
      return main.indexOf(item.key) === -1 && !(report === 'sales' && PAYMENT_FIGURES.indexOf(item.key) !== -1);
    });
    el('report-figures').innerHTML = rest.map(function (item) {
      const label = item.key === 'mixed' ? 'Ventas con pago mixto (ya repartidas)' : item.label;
      return '<dt>' + App.escapeHtml(label) + '</dt><dd>' + App.escapeHtml(formatValue(item.value, item.format)) + '</dd>';
    }).join('');
    el('report-figures-card').hidden = !hasData || !rest.length;
    return byKey;
  }

  function renderBreakdown(items, hasData) {
    const visible = hasData && items.length > 0;
    el('report-breakdown-card').hidden = !visible;
    if (!visible) return;
    const isMoney = report === 'sales';
    setText('report-breakdown-title', isMoney ? 'Cómo pagaron' : 'Distribución');
    const max = Math.max.apply(null, items.map(function (item) { return Number(item.value || 0); }));
    el('report-breakdown').innerHTML = items.map(function (item) {
      const value = Number(item.value || 0);
      const width = max > 0 && value > 0 ? Math.max(2, Math.round((value / max) * 100)) : 0;
      return '<div class="bar-list-row"><div class="bar-list-head">' +
        '<span class="bar-list-label">' + App.escapeHtml(item.label || item.method) + '</span>' +
        '<span class="bar-list-value">' + App.escapeHtml(isMoney ? money(value) : number(value)) + '</span>' +
        '</div><div class="bar-list-track"><div class="bar-list-fill" style="width:' + width + '%"></div></div></div>';
    }).join('');
  }

  function renderTable(payload) {
    const rows = payload.rows || [];
    const columns = (payload.columns || []).filter(function (column) {
      if (report !== 'sales' || !rows.length || OPTIONAL_COLUMNS.indexOf(column.key) === -1) return true;
      return rows.some(function (row) { return Number(row[column.key] || 0) !== 0; });
    });
    function align(column) {
      return isMoneyFormat(column.format) || column.format === 'number' ? ' class="text-right"' : '';
    }
    el('report-thead').innerHTML = '<tr>' + columns.map(function (column) {
      return '<th' + align(column) + '>' + App.escapeHtml(column.label) + '</th>';
    }).join('') + '</tr>';
    if (!rows.length) {
      el('report-tbody').innerHTML = '<tr><td colspan="' + Math.max(1, columns.length) + '" class="empty-state"><strong>Sin datos</strong>No hay registros en este periodo. Prueba con otras fechas.</td></tr>';
      return;
    }
    el('report-tbody').innerHTML = rows.map(function (row) {
      return '<tr>' + columns.map(function (column) {
        return '<td' + align(column) + '>' + App.escapeHtml(formatValue(row[column.key], column.format)) + '</td>';
      }).join('') + '</tr>';
    }).join('');
  }

  function rangeLabel(payload) {
    if (payload.date_from === payload.date_to) return formatValue(payload.date_from, 'date');
    return formatValue(payload.date_from, 'date') + ' a ' + formatValue(payload.date_to, 'date');
  }

  function render(payload) {
    const rows = payload.rows || [];
    setText('report-title', payload.title || 'Reporte');
    setText('report-subtitle', (payload.scope_label || '') + ' · ' + (report === 'inventory' ? 'Existencias de ahora' : rangeLabel(payload)));
    setText('report-rows', plural(rows.length, 'fila', 'filas'));
    const byKey = renderSummary(payload.summary || [], rows.length > 0);
    renderBreakdown(
      report === 'sales'
        ? PAYMENT_FIGURES.map(function (key) { return byKey[key]; }).filter(function (item) {
          return item && (['trade_in_total', 'deposit_total'].indexOf(item.key) === -1 || Number(item.value) > 0);
        })
        : payload.breakdown || [],
      rows.length > 0
    );
    el('report-details').hidden = el('report-breakdown-card').hidden && el('report-figures-card').hidden;
    renderTable(payload);
  }

  // ---------------------------------------------------------------------------
  // Carga y exportación
  // ---------------------------------------------------------------------------
  function filters() {
    const params = [];
    if (App.currentStoreId()) params.push('store_id=' + encodeURIComponent(App.currentStoreId()));
    if (report !== 'inventory') {
      params.push('date_from=' + encodeURIComponent(el('report-from').value));
      params.push('date_to=' + encodeURIComponent(el('report-to').value));
    }
    if (report === 'sales') params.push('group_by=' + encodeURIComponent(el('report-group').value || 'day'));
    if (report === 'personal' && el('personal-report-affects').value) {
      params.push('affects_plante=' + encodeURIComponent(el('personal-report-affects').value));
    }
    return params;
  }

  function exportReport(format) {
    const params = filters();
    params.unshift('report=' + (report === 'personal' ? 'personal_expenses' : report));
    params.push('format=' + format);
    return App.download('/api/reports/export?' + params.join('&'), 'monster_reporte.' + format);
  }

  async function load() {
    const from = el('report-from').value;
    const to = el('report-to').value;
    if (report !== 'inventory' && (!validDate(from) || !validDate(to))) return;
    const request = ++reportRequest;
    const path = report === 'personal' ? 'personal-expenses' : report;
    const params = filters();
    try {
      const payload = await App.api('/api/reports/' + path + (params.length ? '?' + params.join('&') : ''));
      if (request !== reportRequest) return;
      if (report === 'personal') renderPersonal(payload);
      else render(payload);
    } catch (error) {
      if (request === reportRequest) await App.showError(error);
    }
  }

  function selectReport(name) {
    report = name;
    document.querySelectorAll('#report-tabs [data-report]').forEach(function (tab) {
      const active = tab.getAttribute('data-report') === name;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', active ? 'true' : 'false');
      if (active && tab.scrollIntoView) tab.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    });
    el('section-business-reports').hidden = name === 'personal';
    el('section-personal-reports').hidden = name !== 'personal';
    el('report-group-wrap').hidden = name !== 'sales';
    el('report-period').hidden = name === 'inventory';
    const url = new URL(window.location.href);
    if (name === 'sales') url.searchParams.delete('tab');
    else url.searchParams.set('tab', name);
    window.history.replaceState(window.history.state, '', url);
    return load();
  }

  // ---------------------------------------------------------------------------
  // Gastos del negocio
  // ---------------------------------------------------------------------------
  function renderPersonalSummary(summary) {
    let total = 0;
    let affects = 0;
    let nonAffects = 0;
    let count = 0;

    (summary || []).forEach(function (item) {
      if (item.key === 'total_amount') total = item.value;
      if (item.key === 'affects_amount') affects = item.value;
      if (item.key === 'non_affects_amount') nonAffects = item.value;
      if (item.key === 'count') count = item.value;
    });

    setText('personal-stat-total', money(total));
    setText('personal-stat-affects', money(affects));
    setText('personal-stat-non-affects', money(nonAffects));
    setText('personal-stat-count', number(count));
  }

  function renderPersonalTable(rows) {
    const tbody = el('personal-report-tbody');
    if (!tbody) return;
    if (!rows || !rows.length) {
      tbody.innerHTML = '<tr><td colspan="14" class="empty-state"><strong>Sin gastos ni deudas del negocio</strong>No hay registros para el periodo seleccionado.</td></tr>';
      return;
    }
    const canDel = App.isAdmin();
    tbody.innerHTML = rows.map(function (row) {
      const isDeuda = row.expense_type === 'deuda';
      const typeBadge = isDeuda
        ? '<span class="badge badge-warning">Deuda</span>'
        : '<span class="badge badge-neutral">Gasto</span>';

      let statusBadge = '<span class="badge badge-success">Pagado</span>';
      if (isDeuda) {
        if (Number(row.balance || 0) <= 0 || row.status === 'pagada') {
          statusBadge = '<span class="badge badge-success">Pagada</span>';
        } else if (Number(row.paid_amount || 0) > 0 || row.status === 'parcial') {
          statusBadge = '<span class="badge badge-warning">Parcial</span>';
        } else {
          statusBadge = '<span class="badge badge-danger">Pendiente</span>';
        }
      }

      return (
        '<tr>' +
        '<td data-label="Fecha" class="cell-nowrap">' + App.escapeHtml(row.expense_date || '—') + '</td>' +
        '<td data-label="Tipo">' + typeBadge + '</td>' +
        '<td data-label="Tienda">' + App.escapeHtml(row.store_name || '—') + '</td>' +
        '<td data-label="Registró">' + App.escapeHtml(row.user_name || '—') + '</td>' +
        '<td data-label="Descripción"><strong>' + App.escapeHtml(row.description || '—') + '</strong></td>' +
        '<td data-label="Acreedor">' + App.escapeHtml(row.creditor_name || '—') + '</td>' +
        '<td data-label="Observación">' + App.escapeHtml(row.observation || '—') + '</td>' +
        '<td data-label="Plante">' + App.escapeHtml(row.capital_type_label || 'Equipos') + '</td>' +
        '<td data-label="Efecto"><span class="badge ' + (row.affects_plante ? 'badge-danger' : 'badge-neutral') + '">' +
          (row.affects_plante ? 'Resta al plante' : 'Informativo') + '</span></td>' +
        '<td data-label="Total" class="text-right"><strong>' + money(row.amount) + '</strong></td>' +
        '<td data-label="Abonado" class="text-right' + (isDeuda && Number(row.paid_amount || 0) > 0 ? ' text-success' : '') + '">' +
          money(isDeuda ? (row.paid_amount || 0) : row.amount) + '</td>' +
        '<td data-label="Saldo" class="text-right' + (isDeuda && Number(row.balance || 0) > 0 ? ' text-danger' : '') + '">' +
          money(isDeuda ? (row.balance || 0) : 0) + '</td>' +
        '<td data-label="Estado">' + statusBadge + '</td>' +
        '<td data-label="Acciones" class="text-right">' +
          (canDel || (App.state.user && App.state.user.id === row.user_id)
            ? '<button class="btn btn-ghost btn-sm" type="button" data-action="del-personal-report" data-id="' + row.id + '">Eliminar</button>'
            : '') +
        '</td>' +
        '</tr>'
      );
    }).join('');
  }

  function renderPersonal(payload) {
    setText('personal-report-title', payload.title || 'Gastos del negocio');
    setText('personal-report-subtitle', (payload.scope_label || '') + ' · ' + rangeLabel(payload));
    setText('personal-report-rows', plural((payload.rows || []).length, 'registro', 'registros'));
    renderPersonalSummary(payload.summary);
    renderPersonalTable(payload.rows);
  }

  async function deletePersonalFromReport(id) {
    const confirmed = await App.confirm({
      title: '¿Eliminar este registro del negocio?',
      text: 'Se eliminará del registro y dejará de descontar del plante.',
      confirmText: 'Sí, eliminar',
    });
    if (!confirmed) return;
    try {
      await App.api('/api/capital/personal-expenses/' + id, { method: 'DELETE' });
      App.toast('Gasto eliminado.');
      await load();
    } catch (error) {
      await App.showError(error);
    }
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('reports'))) return;

    try {
      setRange(presetRange('month'));

      await App.initStorePicker('page-store', function () {
        loadClosing();
        load();
      }, { allowAll: true });

      el('closing-date').addEventListener('change', function () {
        if (!el('closing-date').value && closingToday) el('closing-date').value = closingToday;
        if (validDate(el('closing-date').value)) loadClosing();
      });
      el('closing-rows').addEventListener('click', onClosingClick);
      // Al volver de cerrar la caja en otra pestaña, el botón ya aparece.
      document.addEventListener('visibilitychange', function () {
        if (!document.hidden) loadClosing();
      });

      el('report-tabs').addEventListener('click', function (event) {
        const tab = event.target.closest('[data-report]');
        if (tab) selectReport(tab.getAttribute('data-report'));
      });
      document.querySelectorAll('[data-preset]').forEach(function (button) {
        button.addEventListener('click', function () {
          setRange(presetRange(button.getAttribute('data-preset')));
          load();
        });
      });
      ['report-from', 'report-to'].forEach(function (id) {
        el(id).addEventListener('change', function () {
          const from = el('report-from');
          const to = el('report-to');
          // Si el rango queda al revés, el otro extremo sigue al que se cambió.
          if (validDate(from.value) && validDate(to.value) && from.value > to.value) {
            if (id === 'report-from') to.value = from.value;
            else from.value = to.value;
          }
          syncPresets();
          load();
        });
      });
      el('report-group').addEventListener('change', load);
      el('personal-report-affects').addEventListener('change', load);
      el('btn-export-csv').addEventListener('click', function () { exportReport('csv'); });
      el('btn-export-xlsx').addEventListener('click', function () { exportReport('xlsx'); });
      el('personal-report-tbody').addEventListener('click', function (event) {
        const button = event.target.closest('button[data-action="del-personal-report"]');
        if (button) deletePersonalFromReport(Number(button.getAttribute('data-id')));
      });

      const wanted = new URLSearchParams(window.location.search).get('tab');
      await Promise.all([
        loadClosing(),
        selectReport(REPORTS.indexOf(wanted) !== -1 ? wanted : 'sales'),
      ]);
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
