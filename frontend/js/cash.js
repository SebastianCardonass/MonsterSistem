/* Caja: apertura, movimientos, cierre, reapertura e historial. */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = { current: null, loading: false };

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

  function todayValue() {
    try {
      return new Intl.DateTimeFormat('en-CA', {
        timeZone: App.state.config.timezone || 'America/Bogota',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      }).format(new Date());
    } catch (error) {
      const now = new Date();
      return now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0') + '-' + String(now.getDate()).padStart(2, '0');
    }
  }

  function businessDate() {
    const input = el('cash-date');
    return input && input.value ? input.value : todayValue();
  }

  function storeId() {
    return App.currentStoreId();
  }

  function setHidden(id, hidden) {
    const node = el(id);
    if (node) node.hidden = !!hidden;
  }

  function differenceClass(node, value) {
    if (!node) return;
    node.classList.remove('text-danger', 'text-success');
    if (value == null) return;
    if (Number(value) < 0) node.classList.add('text-danger');
    if (Number(value) > 0) node.classList.add('text-success');
  }

  function statusLabel(status) {
    const labels = { abierta: 'Caja abierta', cerrada: 'Caja cerrada', sin_apertura: 'Sin apertura' };
    return labels[status] || 'Sin apertura';
  }

  function statusBadgeClass(status) {
    if (status === 'abierta') return 'badge badge-active';
    if (status === 'cerrada') return 'badge badge-inactive';
    return 'badge badge-warning';
  }

  function renderCurrent(data) {
    local.current = data;
    const status = data.is_open ? 'abierta' : (data.closing ? 'cerrada' : 'sin_apertura');
    const badge = el('cash-status');
    if (badge) {
      badge.className = statusBadgeClass(status);
      badge.textContent = statusLabel(status);
    }
    setText('cash-title', 'Caja del ' + App.formatDateTime(data.business_date + 'T12:00:00Z', true));
    setText(
      'cash-subtitle',
      (data.store ? data.store.name : 'Tienda') + ' · ' +
      (data.is_today ? 'Hoy' : 'Fecha seleccionada') + ' · ' +
      (status === 'abierta' ? 'Operaciones habilitadas' : status === 'cerrada' ? 'Consulta y reapertura' : 'Registra la apertura para comenzar')
    );

    setHidden('btn-cash-open', !data.can_open);
    setHidden('btn-cash-income', !data.can_close);
    setHidden('btn-cash-expense', !data.can_close);
    setHidden('btn-cash-close', !data.can_close);
    setHidden('btn-cash-reopen', !data.can_reopen);
    setHidden('btn-cash-download', !data.can_reopen);

    setText('cash-opening', money(data.totals.opening));
    setText(
      'cash-opened-by',
      data.opening
        ? 'Por ' + (data.opening.user_name || '—') + ' · ' + App.formatDateTime(data.opening.opened_at)
        : 'Sin apertura registrada'
    );
    setText('cash-sales-cash', money(data.sales.cash));
    setText('cash-sales-count', number(data.sales.count) + ' ventas completadas');
    setText('cash-income', money(data.totals.income));
    setText('cash-expenses', money(data.totals.expenses));
    setText('cash-expected', money(data.totals.expected_cash));
    setText('cash-counted', data.totals.counted_cash == null ? '—' : money(data.totals.counted_cash));
    setText('cash-counted-hint', data.totals.counted_cash == null ? 'Disponible al cerrar' : 'Conteo del cierre');
    setText('cash-difference', data.totals.difference == null ? '—' : money(data.totals.difference));
    differenceClass(el('cash-difference'), data.totals.difference);
    setText('cash-sales-total', money(data.sales.total));
    setText('cash-sales-mixed', 'Mixto: ' + money(data.sales.mixed));

    setText('pay-cash', money(data.sales.cash));
    setText('pay-transfer', money(data.sales.transfer));
    setText('pay-card', money(data.sales.card));
    setText('pay-mixed', money(data.sales.mixed));
    setText('pay-trade-in', money(data.sales.trade_in_total));
    setHidden('pay-trade-in-label', !data.sales.trade_in_total);
    setHidden('pay-trade-in', !data.sales.trade_in_total);
    setText('pay-deposit', money(data.sales.deposit_total));
    setHidden('pay-deposit-label', !data.sales.deposit_total);
    setHidden('pay-deposit', !data.sales.deposit_total);
    setText('pay-total', money(data.sales.total));

    const closing = data.closing;
    if (closing) {
      setText('closing-status', closing.status === 'reabierta' ? 'Reabierta' : 'Cerrada');
      setText('closing-user', closing.user_name || '—');
      setText('closing-at', App.formatDateTime(closing.closed_at));
      setText('closing-notes', closing.notes || '—');
      setText(
        'closing-reopen',
        closing.reopened_at
          ? (closing.reopened_by_name || '—') + ' · ' + App.formatDateTime(closing.reopened_at) + ' · ' + (closing.reopen_reason || '')
          : 'No reabierta'
      );
    } else {
      setText('closing-status', 'Sin cierre');
      setText('closing-user', '—');
      setText('closing-at', '—');
      setText('closing-notes', '—');
      setText('closing-reopen', '—');
    }

    renderMovements(data.movements || []);
  }

  function renderMovements(items) {
    const body = el('movements-tbody');
    if (!body) return;
    setText('movements-count', number(items.length));
    if (!items.length) {
      body.innerHTML = '<tr><td colspan="5" class="empty-state"><strong>Sin movimientos</strong>Esta fecha todavía no tiene entradas ni salidas de efectivo.</td></tr>';
      return;
    }
    body.innerHTML = items.map(function (movement) {
      const income = movement.movement_type === 'ingreso';
      const amount = (income ? '+' : '−') + ' ' + money(movement.amount);
      return [
        '<tr>',
        '  <td class="cell-muted">' + App.escapeHtml(App.formatDateTime(movement.created_at)) + '</td>',
        '  <td><span class="badge ' + (income ? 'badge-active' : 'badge-danger') + '">' + (income ? 'Ingreso' : 'Egreso') + '</span></td>',
        '  <td>' + App.escapeHtml(movement.concept || '—') + (movement.reference_type ? '<span class="cell-muted"> · ' + App.escapeHtml(movement.reference_type) + ' #' + App.escapeHtml(movement.reference_id || '') + '</span>' : '') + '</td>',
        '  <td class="cell-muted">' + App.escapeHtml(movement.user_name || '—') + '</td>',
        '  <td class="text-right cell-strong ' + (income ? 'text-success' : 'text-danger') + '">' + App.escapeHtml(amount) + '</td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  function renderClosings(items) {
    const body = el('closings-tbody');
    if (!body) return;
    if (!items.length) {
      body.innerHTML = '<tr><td colspan="9" class="empty-state"><strong>Sin cierres</strong>Cuando cierres la caja aparecerá aquí.</td></tr>';
      return;
    }
    body.innerHTML = items.map(function (closing) {
      const difference = closing.difference == null ? '—' : money(closing.difference);
      const cls = Number(closing.difference) < 0 ? 'text-danger' : Number(closing.difference) > 0 ? 'text-success' : '';
      return [
        '<tr>',
        '  <td class="cell-strong">' + App.escapeHtml(App.formatDateTime(closing.business_date + 'T12:00:00Z', true)) + '</td>',
        '  <td class="text-right">' + App.escapeHtml(money(closing.opening_amount)) + '</td>',
        '  <td class="text-right">' + App.escapeHtml(money(closing.sales_total)) + '</td>',
        '  <td class="text-right">' + App.escapeHtml(money(closing.expected_cash)) + '</td>',
        '  <td class="text-right">' + App.escapeHtml(money(closing.counted_cash)) + '</td>',
        '  <td class="text-right cell-strong ' + cls + '">' + App.escapeHtml(difference) + '</td>',
        '  <td><span class="badge ' + (closing.status === 'reabierta' ? 'badge-warning' : 'badge-inactive') + '">' + (closing.status === 'reabierta' ? 'Reabierta' : 'Cerrada') + '</span></td>',
        '  <td class="cell-muted">' + App.escapeHtml(closing.notes || '—') + '</td>',
        '  <td class="text-right">' + (closing.status === 'cerrada'
          ? '<button class="btn btn-ghost btn-sm" type="button" data-closing-store="' + closing.store_id + '" data-closing-date="' + App.escapeHtml(closing.business_date) + '">Descargar</button>'
          : '') + '</td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  function currentQuery() {
    const params = [];
    if (storeId()) params.push('store_id=' + encodeURIComponent(storeId()));
    params.push('business_date=' + encodeURIComponent(businessDate()));
    return '/api/cash/current?' + params.join('&');
  }

  function closingsQuery() {
    const params = ['limit=30'];
    if (storeId()) params.push('store_id=' + encodeURIComponent(storeId()));
    return '/api/cash/closings?' + params.join('&');
  }

  async function loadClosings() {
    try {
      const data = await App.api(closingsQuery());
      renderClosings(data || []);
    } catch (error) {
      await App.showError(error);
    }
  }

  async function load() {
    if (local.loading) return;
    if (!storeId()) {
      await App.showError(new App.ApiError('Selecciona una tienda para trabajar con la caja.', 422));
      return;
    }
    local.loading = true;
    const button = el('btn-cash-refresh');
    if (button) button.disabled = true;
    try {
      const data = await App.api(currentQuery());
      renderCurrent(data);
    } catch (error) {
      await App.showError(error);
    } finally {
      local.loading = false;
      if (button) button.disabled = false;
    }
  }

  async function refreshAll() {
    await load();
    await loadClosings();
  }

  function downloadClosing(store, date) {
    return App.download(
      '/api/cash/closing.pdf?store_id=' + encodeURIComponent(store) + '&business_date=' + encodeURIComponent(date),
      'Cierre-' + date + '.pdf'
    );
  }

  function payloadBase() {
    return {
      store_id: storeId(),
      business_date: businessDate(),
    };
  }

  async function openCash() {
    const result = await App.formFire({
      icon: 'question',
      title: 'Abrir caja',
      html: [
        '<p class="small muted">' + App.escapeHtml(App.state.user ? App.state.user.full_name : '') + ' · ' + App.escapeHtml(businessDate()) + '</p>',
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label for="cash-open-amount">Monto de apertura</label>',
        '    <input type="number" id="cash-open-amount" min="0" step="100" value="0">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="cash-open-notes">Notas (opcional)</label>',
        '    <textarea id="cash-open-notes" maxlength="500" placeholder="Observaciones de la apertura"></textarea>',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Abrir caja',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const amount = Number(el('cash-open-amount').value || 0);
        if (!Number.isFinite(amount) || amount < 0) {
          window.Swal.showValidationMessage('El monto de apertura debe ser mayor o igual a cero.');
          return false;
        }
        return {
          opening_amount: amount,
          notes: (el('cash-open-notes').value || '').trim(),
        };
      },
    }, function (value) {
      return App.api('/api/cash/open', {
        method: 'POST',
        body: Object.assign(payloadBase(), value),
      });
    });
    if (!result.isConfirmed) return;
    try {
      await App.toast('Caja abierta.');
      await refreshAll();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  async function addMovement(type) {
    const isIncome = type === 'ingreso';
    const result = await App.formFire({
      icon: 'question',
      title: isIncome ? 'Registrar ingreso' : 'Registrar egreso',
      html: [
        '<p class="small muted">Solo se permiten movimientos en efectivo.</p>',
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label for="cash-move-concept">Concepto</label>',
        '    <input type="text" id="cash-move-concept" maxlength="200" placeholder="' + (isIncome ? 'Ej.: Fondo adicional, cobro pendiente' : 'Ej.: Compra de bolsas, domicilio') + '">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="cash-move-amount">Monto</label>',
        '    <input type="number" id="cash-move-amount" min="1" step="100" value="">',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: isIncome ? 'Registrar ingreso' : 'Registrar egreso',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const concept = (el('cash-move-concept').value || '').trim();
        const amount = Number(el('cash-move-amount').value || 0);
        if (concept.length < 3) {
          window.Swal.showValidationMessage('Escribe un concepto de al menos 3 caracteres.');
          return false;
        }
        if (!Number.isFinite(amount) || amount <= 0) {
          window.Swal.showValidationMessage('El monto debe ser mayor que cero.');
          return false;
        }
        return {
          movement_type: type,
          concept: concept,
          amount: amount,
          payment_method: 'efectivo',
        };
      },
    }, function (value) {
      return App.api('/api/cash/movements', {
        method: 'POST',
        body: Object.assign(payloadBase(), value),
      });
    });
    if (!result.isConfirmed) return;
    try {
      await App.toast(isIncome ? 'Ingreso registrado.' : 'Egreso registrado.');
      await refreshAll();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  async function closeCash() {
    const expected = local.current ? Number(local.current.totals.expected_cash || 0) : 0;
    const result = await App.formFire({
      icon: 'warning',
      title: 'Cerrar caja',
      html: [
        '<p class="small">Efectivo esperado: <strong>' + App.escapeHtml(money(expected)) + '</strong></p>',
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label for="cash-close-counted">Efectivo contado</label>',
        '    <input type="number" id="cash-close-counted" min="0" step="100" value="' + expected + '">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="cash-close-notes">Notas (opcional)</label>',
        '    <textarea id="cash-close-notes" maxlength="500" placeholder="Novedades del cierre"></textarea>',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Cerrar caja',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusCancel: true,
      preConfirm: function () {
        const counted = Number(el('cash-close-counted').value || 0);
        if (!Number.isFinite(counted) || counted < 0) {
          window.Swal.showValidationMessage('El efectivo contado debe ser mayor o igual a cero.');
          return false;
        }
        return {
          counted_cash: counted,
          notes: (el('cash-close-notes').value || '').trim(),
        };
      },
    }, function (value) {
      return App.api('/api/cash/close', {
        method: 'POST',
        body: Object.assign(payloadBase(), value),
      });
    });
    if (!result.isConfirmed) return;
    try {
      const closed = payloadBase();
      await refreshAll();
      const next = await App.fire({
        icon: 'success',
        title: 'Caja cerrada',
        text: 'El cierre del día ya está listo. También queda en Reportes.',
        showCancelButton: true,
        confirmButtonText: 'Descargar cierre',
        cancelButtonText: 'Ahora no',
        reverseButtons: true,
      });
      if (next.isConfirmed) await downloadClosing(closed.store_id, closed.business_date);
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  async function reopenCash() {
    const result = await App.formFire({
      icon: 'warning',
      title: 'Reabrir caja',
      html: '<p class="small">La caja volverá a aceptar movimientos. El motivo queda en auditoría.</p>',
      input: 'textarea',
      inputPlaceholder: 'Motivo de la reapertura (5 a 500 caracteres)',
      inputAttributes: { maxlength: '500', 'aria-label': 'Motivo de la reapertura' },
      showCancelButton: true,
      confirmButtonText: 'Reabrir caja',
      cancelButtonText: 'Cancelar',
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
    }, function (value) {
      return App.api('/api/cash/reopen', {
        method: 'POST',
        body: Object.assign(payloadBase(), { reason: value }),
      });
    });
    if (!result.isConfirmed) return;
    try {
      await App.toast('Caja reabierta.');
      await refreshAll();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('cash'))) return;

    try {
      const dateInput = el('cash-date');
      if (dateInput) {
        const wanted = new URLSearchParams(window.location.search).get('date') || '';
        dateInput.value = /^\d{4}-\d{2}-\d{2}$/.test(wanted) ? wanted : todayValue();
        dateInput.addEventListener('change', function () { refreshAll().catch(App.showError); });
      }
      await App.initStorePicker('page-store', function () {
        refreshAll().catch(App.showError);
      }, { allowAll: false });

      const refresh = el('btn-cash-refresh');
      if (refresh) refresh.addEventListener('click', function () { refreshAll().catch(App.showError); });
      const closingsRefresh = el('btn-closings-refresh');
      if (closingsRefresh) closingsRefresh.addEventListener('click', function () { loadClosings().catch(App.showError); });

      const openButton = el('btn-cash-open');
      if (openButton) openButton.addEventListener('click', function () { openCash().catch(App.showError); });
      const incomeButton = el('btn-cash-income');
      if (incomeButton) incomeButton.addEventListener('click', function () { addMovement('ingreso').catch(App.showError); });
      const expenseButton = el('btn-cash-expense');
      if (expenseButton) expenseButton.addEventListener('click', function () { addMovement('egreso').catch(App.showError); });
      const closeButton = el('btn-cash-close');
      if (closeButton) closeButton.addEventListener('click', function () { closeCash().catch(App.showError); });
      const reopenButton = el('btn-cash-reopen');
      if (reopenButton) reopenButton.addEventListener('click', function () { reopenCash().catch(App.showError); });

      const downloadButton = el('btn-cash-download');
      if (downloadButton) downloadButton.addEventListener('click', function () { downloadClosing(storeId(), businessDate()); });
      const closingsBody = el('closings-tbody');
      if (closingsBody) {
        closingsBody.addEventListener('click', function (event) {
          const button = event.target.closest('button[data-closing-date]');
          if (button) downloadClosing(button.getAttribute('data-closing-store'), button.getAttribute('data-closing-date'));
        });
      }

      await refreshAll();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
