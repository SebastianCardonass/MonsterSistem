/* Reportes: filtros, resumen, tabla y exportación CSV/Excel. */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = { payload: null, loading: false };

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

  function dateValue(date) {
    try {
      return new Intl.DateTimeFormat('en-CA', {
        timeZone: App.state.config.timezone || 'America/Bogota',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      }).format(date);
    } catch (error) {
      return date.getFullYear() + '-' + String(date.getMonth() + 1).padStart(2, '0') + '-' + String(date.getDate()).padStart(2, '0');
    }
  }

  function monthRange() {
    const now = new Date();
    const first = new Date(now.getFullYear(), now.getMonth(), 1);
    return { from: dateValue(first), to: dateValue(now) };
  }

  function reportType() {
    return el('report-type') ? el('report-type').value : 'sales';
  }

  function formatValue(value, format) {
    if (value === null || value === undefined || value === '') return '—';
    if (format === 'money') return money(value);
    if (format === 'number') return number(value);
    if (format === 'boolean') return value ? 'Sí' : 'No';
    if (format === 'date') {
      const text = String(value);
      if (text.length === 10) return App.formatDateTime(text + 'T12:00:00Z', true);
      return App.formatDateTime(text);
    }
    return String(value);
  }

  function renderSummary(summary) {
    const container = el('report-summary');
    if (!container) return;
    if (!summary || !summary.length) {
      container.innerHTML = '<article class="stat-card"><span class="stat-label">Sin datos</span><strong class="stat-value">—</strong><span class="stat-hint">Ajusta los filtros.</span></article>';
      return;
    }
    container.innerHTML = summary.map(function (item) {
      const value = formatValue(item.value, item.format);
      const cls = item.format === 'money' && Number(item.value) < 0 ? ' text-danger' : '';
      return [
        '<article class="stat-card">',
        '  <span class="stat-label">' + App.escapeHtml(item.label) + '</span>',
        '  <strong class="stat-value' + cls + '">' + App.escapeHtml(value) + '</strong>',
        '</article>',
      ].join('');
    }).join('');
  }

  function renderBreakdown(items) {
    const card = el('report-breakdown-card');
    const container = el('report-breakdown');
    if (!card || !container) return;
    if (!items || !items.length) {
      card.hidden = true;
      container.innerHTML = '';
      return;
    }
    card.hidden = false;
    const isMoney = reportType() === 'sales';
    const max = Math.max.apply(null, items.map(function (item) {
      return Number(item.value || 0);
    }));
    container.innerHTML = items.map(function (item) {
      const value = Number(item.value || 0);
      const width = max > 0 ? Math.max(2, Math.round((value / max) * 100)) : 2;
      const label = isMoney ? money(value) : number(value);
      return [
        '<div class="bar-list-row">',
        '  <div class="bar-list-head">',
        '    <span class="bar-list-label">' + App.escapeHtml(item.label || item.method) + '</span>',
        '    <span class="bar-list-value">' + App.escapeHtml(label) + (item.count != null && item.count !== item.value ? ' · ' + number(item.count) : '') + '</span>',
        '  </div>',
        '  <div class="bar-list-track"><div class="bar-list-fill" style="width:' + width + '%"></div></div>',
        '</div>',
      ].join('');
    }).join('');
  }

  function renderTable(payload) {
    const thead = el('report-thead');
    const tbody = el('report-tbody');
    if (!thead || !tbody) return;
    const columns = payload.columns || [];
    thead.innerHTML = '<tr>' + columns.map(function (column) {
      const right = column.format === 'money' || column.format === 'number' ? ' class="text-right"' : '';
      return '<th' + right + '>' + App.escapeHtml(column.label) + '</th>';
    }).join('') + '</tr>';

    if (!payload.rows || !payload.rows.length) {
      tbody.innerHTML = '<tr><td colspan="' + Math.max(1, columns.length) + '" class="empty-state"><strong>Sin datos</strong>No hay registros para el periodo y filtros seleccionados.</td></tr>';
      return;
    }

    tbody.innerHTML = payload.rows.map(function (row) {
      return '<tr>' + columns.map(function (column) {
        const value = formatValue(row[column.key], column.format);
        const right = column.format === 'money' || column.format === 'number' ? ' class="text-right"' : '';
        return '<td' + right + '>' + App.escapeHtml(value) + '</td>';
      }).join('') + '</tr>';
    }).join('');
  }

  function render(payload) {
    local.payload = payload;
    setText('report-title', payload.title || 'Reporte');
    setText('report-subtitle', (payload.scope_label || '') + ' · ' + formatValue(payload.date_from, 'date') + ' a ' + formatValue(payload.date_to, 'date'));
    setText('report-scope', payload.scope_label || '—');
    setText('report-rows', number((payload.rows || []).length) + ' filas');
    renderSummary(payload.summary);
    renderBreakdown(payload.breakdown);
    renderTable(payload);
  }

  function filters() {
    const params = [];
    if (App.currentStoreId()) params.push('store_id=' + encodeURIComponent(App.currentStoreId()));
    const from = el('report-from') ? el('report-from').value : '';
    const to = el('report-to') ? el('report-to').value : '';
    if (from) params.push('date_from=' + encodeURIComponent(from));
    if (to) params.push('date_to=' + encodeURIComponent(to));
    if (reportType() === 'sales' && el('report-group')) {
      params.push('group_by=' + encodeURIComponent(el('report-group').value || 'day'));
    }
    return params;
  }

  function apiUrl() {
    const params = filters();
    return '/api/reports/' + encodeURIComponent(reportType()) + (params.length ? '?' + params.join('&') : '');
  }

  function exportUrl(format) {
    const params = filters();
    params.unshift('report=' + encodeURIComponent(reportType()));
    params.push('format=' + encodeURIComponent(format));
    return '/api/reports/export?' + params.join('&');
  }

  async function load() {
    if (local.loading) return;
    local.loading = true;
    const button = el('btn-report-apply');
    if (button) button.disabled = true;
    try {
      const payload = await App.api(apiUrl());
      render(payload);
    } catch (error) {
      await App.showError(error);
    } finally {
      local.loading = false;
      if (button) button.disabled = false;
    }
  }

  async function exportReport(format) {
    try {
      App.loading('Generando archivo…');
      const response = await window.fetch(exportUrl(format), { credentials: 'same-origin' });
      if (!response.ok) {
        let message = 'No se pudo generar el archivo.';
        try {
          const payload = await response.json();
          message = payload.message || message;
        } catch (error) {
          /* respuesta no JSON */
        }
        throw new App.ApiError(message, response.status);
      }
      const blob = await response.blob();
      const disposition = response.headers.get('Content-Disposition') || '';
      const match = disposition.match(/filename="([^"]+)"/);
      const filename = match ? match[1] : 'monster_reporte.' + format;
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.setTimeout(function () { window.URL.revokeObjectURL(url); }, 2000);
      App.closeLoading();
      await App.toast('Archivo generado.');
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // ---------------------------------------------------------------------------
  // Gastos Personales (Sección completamente separada de los reportes del negocio)
  // ---------------------------------------------------------------------------
  let currentSection = 'business';
  const personalLocal = { payload: null, loading: false };

  function switchSection(section) {
    currentSection = section;
    const isBusiness = section === 'business';

    const tabBiz = el('tab-business-reports');
    const tabPer = el('tab-personal-reports');
    if (tabBiz) {
      tabBiz.classList.toggle('is-active', isBusiness);
      tabBiz.setAttribute('aria-selected', isBusiness ? 'true' : 'false');
    }
    if (tabPer) {
      tabPer.classList.toggle('is-active', !isBusiness);
      tabPer.setAttribute('aria-selected', !isBusiness ? 'true' : 'false');
    }

    const secBiz = el('section-business-reports');
    const secPer = el('section-personal-reports');
    if (secBiz) secBiz.hidden = !isBusiness;
    if (secPer) secPer.hidden = isBusiness;

    if (!isBusiness) {
      if (!personalLocal.payload) {
        loadPersonalReport().catch(App.showError);
      }
    }
  }

  function personalFilters() {
    const params = [];
    if (App.currentStoreId()) params.push('store_id=' + encodeURIComponent(App.currentStoreId()));
    const from = el('personal-report-from') ? el('personal-report-from').value : '';
    const to = el('personal-report-to') ? el('personal-report-to').value : '';
    const affects = el('personal-report-affects') ? el('personal-report-affects').value : '';
    if (from) params.push('date_from=' + encodeURIComponent(from));
    if (to) params.push('date_to=' + encodeURIComponent(to));
    if (affects) params.push('affects_plante=' + encodeURIComponent(affects));
    return params;
  }

  function personalApiUrl() {
    const params = personalFilters();
    return '/api/reports/personal-expenses' + (params.length ? '?' + params.join('&') : '');
  }

  function personalExportUrl(format) {
    const params = personalFilters();
    params.unshift('report=personal_expenses');
    params.push('format=' + encodeURIComponent(format));
    return '/api/reports/export?' + params.join('&');
  }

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

  async function loadPersonalReport() {
    if (personalLocal.loading) return;
    personalLocal.loading = true;
    const button = el('btn-personal-report-apply');
    if (button) button.disabled = true;
    try {
      const payload = await App.api(personalApiUrl());
      personalLocal.payload = payload;
      setText('personal-report-title', payload.title || 'Reporte de gastos personales');
      setText('personal-report-subtitle', (payload.scope_label || '') + ' · ' + formatValue(payload.date_from, 'date') + ' a ' + formatValue(payload.date_to, 'date'));
      setText('personal-report-scope', payload.scope_label || '—');
      setText('personal-report-rows', number((payload.rows || []).length) + ' registros');
      renderPersonalSummary(payload.summary);
      renderPersonalTable(payload.rows);
    } catch (error) {
      await App.showError(error);
    } finally {
      personalLocal.loading = false;
      if (button) button.disabled = false;
    }
  }

  async function exportPersonalReport(format) {
    try {
      App.loading('Generando exportación de gastos del negocio…');
      const response = await window.fetch(personalExportUrl(format), { credentials: 'same-origin' });
      if (!response.ok) {
        let message = 'No se pudo generar el archivo de gastos del negocio.';
        try {
          const payload = await response.json();
          message = payload.message || message;
        } catch (e) {
          /* noop */
        }
        throw new App.ApiError(message, response.status);
      }
      const blob = await response.blob();
      const disposition = response.headers.get('Content-Disposition') || '';
      const match = disposition.match(/filename="([^"]+)"/);
      const filename = match ? match[1] : 'monster_gastos_personales.' + format;
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.setTimeout(function () { window.URL.revokeObjectURL(url); }, 2000);
      App.closeLoading();
      await App.toast('Archivo de gastos descargado.');
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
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
      App.toast('Gasto personal eliminado.');
      personalLocal.payload = null;
      await loadPersonalReport();
    } catch (error) {
      await App.showError(error);
    }
  }

  function toggleGroup() {
    const wrap = el('report-group-wrap');
    if (wrap) wrap.hidden = reportType() !== 'sales';
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('reports'))) return;

    try {
      const range = monthRange();
      const from = el('report-from');
      const to = el('report-to');
      if (from) from.value = range.from;
      if (to) to.value = range.to;

      const perFrom = el('personal-report-from');
      const perTo = el('personal-report-to');
      if (perFrom) perFrom.value = range.from;
      if (perTo) perTo.value = range.to;

      await App.initStorePicker('page-store', function () {
        if (currentSection === 'personal') {
          loadPersonalReport().catch(App.showError);
        } else {
          load().catch(App.showError);
        }
      }, { allowAll: true });

      const tabBiz = el('tab-business-reports');
      const tabPer = el('tab-personal-reports');
      if (tabBiz) tabBiz.addEventListener('click', function () { switchSection('business'); });
      if (tabPer) tabPer.addEventListener('click', function () { switchSection('personal'); });

      const type = el('report-type');
      if (type) type.addEventListener('change', function () { toggleGroup(); load().catch(App.showError); });
      const apply = el('btn-report-apply');
      if (apply) apply.addEventListener('click', function () { load().catch(App.showError); });
      const reset = el('btn-report-reset');
      if (reset) {
        reset.addEventListener('click', function () {
          const current = monthRange();
          if (from) from.value = current.from;
          if (to) to.value = current.to;
          load().catch(App.showError);
        });
      }
      const csv = el('btn-export-csv');
      if (csv) csv.addEventListener('click', function () { exportReport('csv').catch(App.showError); });
      const xlsx = el('btn-export-xlsx');
      if (xlsx) xlsx.addEventListener('click', function () { exportReport('xlsx').catch(App.showError); });

      const perApply = el('btn-personal-report-apply');
      if (perApply) perApply.addEventListener('click', function () { loadPersonalReport().catch(App.showError); });
      const perReset = el('btn-personal-report-reset');
      if (perReset) {
        perReset.addEventListener('click', function () {
          const current = monthRange();
          if (perFrom) perFrom.value = current.from;
          if (perTo) perTo.value = current.to;
          loadPersonalReport().catch(App.showError);
        });
      }
      const perCsv = el('btn-personal-export-csv');
      if (perCsv) perCsv.addEventListener('click', function () { exportPersonalReport('csv').catch(App.showError); });
      const perXlsx = el('btn-personal-export-xlsx');
      if (perXlsx) perXlsx.addEventListener('click', function () { exportPersonalReport('xlsx').catch(App.showError); });
      const perTbody = el('personal-report-tbody');
      if (perTbody) {
        perTbody.addEventListener('click', function (event) {
          const button = event.target.closest('button[data-action="del-personal-report"]');
          if (!button) return;
          deletePersonalFromReport(Number(button.getAttribute('data-id'))).catch(App.showError);
        });
      }

      toggleGroup();
      const urlTab = new URLSearchParams(window.location.search).get('tab');
      if (urlTab === 'personal') {
        switchSection('personal');
      } else {
        await load();
      }
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
