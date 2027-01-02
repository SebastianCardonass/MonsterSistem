/* MONSTER - Apartados: separar un equipo una semana, recibo, entrega y saldo. */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    items: [],
    devices: [],
    people: [],
    device: null,
    person: null,
    request: 0,
    saving: false,
  };

  const BADGES = {
    activo: 'badge-info',
    completado: 'badge-active',
    vencido: 'badge-warning',
    cancelado: 'badge-inactive',
    anulado: 'badge-inactive',
  };

  function el(id) { return document.getElementById(id); }
  function esc(value) { return App.escapeHtml(value == null ? '' : value); }
  function setText(id, value) { el(id).textContent = value; }
  function money(value) { return App.formatMoney(value); }
  function numberOf(id) { return Number(el(id).value || 0); }

  function deviceMeta(device) {
    return [device.color, device.memory_gb ? device.memory_gb + ' GB' : ''].filter(Boolean).join(' · ');
  }

  function remaining(item) {
    const days = Math.ceil((new Date(item.expires_at) - Date.now()) / 86400000);
    if (days <= 0) return 'Vence hoy';
    return days === 1 ? 'Queda 1 día' : 'Quedan ' + days + ' días';
  }

  // -----------------------------------------------------------------------
  // Listado
  // -----------------------------------------------------------------------
  function statusCell(item) {
    let hint = '';
    if (item.status === 'activo') hint = remaining(item);
    else if (item.credit_balance > 0) hint = 'Saldo ' + money(item.credit_balance);
    else if (item.sale_receipt_number) hint = item.sale_receipt_number;
    else if (item.credit_used > 0) hint = 'Saldo usado';
    return '<span class="badge ' + (BADGES[item.status] || '') + '">' + esc(item.status_label) + '</span>' +
      (hint ? '<br><span class="cell-muted">' + esc(hint) + '</span>' : '');
  }

  function actions(item) {
    const list = [];
    if (item.status === 'activo') {
      list.push('<button class="btn btn-primary btn-sm" type="button" data-action="deliver" data-id="' + item.id + '">Entregar</button>');
    } else if (item.credit_balance > 0) {
      list.push('<button class="btn btn-primary btn-sm" type="button" data-action="credit" data-id="' + item.id + '">Usar saldo</button>');
    }
    list.push('<a class="btn btn-ghost btn-sm" href="' + item.receipt_path + '" target="_blank" rel="noopener">Recibo</a>');
    if (item.status === 'activo') {
      list.push('<button class="btn btn-ghost btn-sm" type="button" data-action="cancel" data-id="' + item.id + '">Cancelar</button>');
      if (App.can('sales_cancel')) {
        list.push('<button class="btn btn-ghost btn-sm" type="button" data-action="void" data-id="' + item.id + '">Anular</button>');
      }
    }
    return list.join('');
  }

  function render(data) {
    local.items = data.items;
    const summary = data.summary;
    setText('stat-active', summary.active_count);
    setText('stat-soon', summary.expiring_soon);
    setText('stat-deposits', money(summary.active_deposits));
    setText('stat-credit', money(summary.credit_balance));
    setText('layaways-count', local.items.length + (local.items.length === 1 ? ' apartado' : ' apartados'));
    const tbody = el('layaways-tbody');
    if (!local.items.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty-state"><strong>Sin apartados</strong>Usa «Apartar equipo» para registrar el primero o cambia los filtros.</td></tr>';
      return;
    }
    tbody.innerHTML = local.items.map(function (item) {
      const device = item.device || {};
      const person = item.person || {};
      return [
        '<tr>',
        '<td data-label="Equipo"><strong>' + esc(device.title) + '</strong><br><span class="cell-muted">' +
          esc([item.number, deviceMeta(device)].filter(Boolean).join(' · ')) + '</span>' +
          '<br><span class="cell-muted mono">' + esc(device.imei) + '</span></td>',
        '<td data-label="Cliente">' + esc(person.full_name || '—') +
          (person.phone ? '<br><span class="cell-muted">' + esc(person.phone) + '</span>' : '') + '</td>',
        '<td data-label="Precio" class="text-right">' + money(item.agreed_price) +
          (item.trade_in_value > 0
            ? '<br><span class="cell-muted">Entrega ' + esc(item.trade_in_description) + ' por ' + money(item.trade_in_value) + '</span>'
            : '') + '</td>',
        '<td data-label="Abono" class="text-right">' + money(item.deposit_amount) +
          (item.status === 'activo' ? '<br><span class="cell-muted">Falta ' + money(item.balance) + '</span>' : '') + '</td>',
        '<td data-label="Estado">' + statusCell(item) + '</td>',
        '<td data-label="Acciones"><div class="table-actions">' + actions(item) + '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function load() {
    const request = ++local.request;
    const params = new URLSearchParams();
    if (App.currentStoreId()) params.set('store_id', App.currentStoreId());
    if (el('layaway-status').value) params.set('status', el('layaway-status').value);
    const search = el('layaway-search').value.trim();
    if (search) params.set('search', search);
    const data = await App.api('/api/layaways?' + params.toString());
    if (request === local.request) render(data);
  }

  // -----------------------------------------------------------------------
  // Registrar
  // -----------------------------------------------------------------------
  function resetForm() {
    local.device = null;
    local.person = null;
    ['lay-device-search', 'lay-person-search', 'lay-price', 'lay-deposit', 'lay-trade-description',
      'lay-trade-value', 'lay-notes', 'lay-document', 'lay-first-name', 'lay-last-name', 'lay-phone',
    ].forEach(function (id) { el(id).value = ''; });
    el('lay-document-type').value = 'CC';
    el('lay-has-trade').checked = false;
    el('lay-new-person').checked = false;
    window.PaymentFields.reset('lay-pay');
    syncForm();
    renderDevice();
    renderPerson();
  }

  function syncForm() {
    el('lay-trade-fields').hidden = !el('lay-has-trade').checked;
    const isNew = el('lay-new-person').checked;
    el('lay-person-new').hidden = !isNew;
    el('lay-person-find').hidden = isNew;
    updateBalance();
  }

  function balance() {
    return numberOf('lay-price') - numberOf('lay-deposit') -
      (el('lay-has-trade').checked ? numberOf('lay-trade-value') : 0);
  }

  function updateBalance() {
    setText('lay-balance', money(Math.max(0, balance())));
  }

  function selected(title, meta, action) {
    return '<div><strong>' + esc(title) + '</strong><p class="small muted">' + esc(meta) + '</p></div>' +
      '<button class="btn btn-ghost btn-sm" type="button" data-clear="' + action + '">Cambiar</button>';
  }

  function renderDevice() {
    const chosen = local.device;
    el('lay-device-selected').hidden = !chosen;
    el('lay-device-find').hidden = !!chosen;
    el('lay-device-results').innerHTML = '';
    if (chosen) {
      el('lay-device-selected').innerHTML = selected(chosen.title, [chosen.imei, deviceMeta(chosen)].filter(Boolean).join(' · '), 'device');
    }
  }

  function renderPerson() {
    const chosen = local.person;
    el('lay-person-selected').hidden = !chosen;
    el('lay-person-search-group').hidden = !!chosen;
    el('lay-person-results').innerHTML = '';
    if (chosen) {
      el('lay-person-selected').innerHTML = selected(
        chosen.full_name,
        [chosen.document_type + ' ' + chosen.document_number, chosen.phone].filter(Boolean).join(' · '),
        'person'
      );
    }
  }

  function results(container, items, empty, line) {
    container.innerHTML = items.length
      ? items.map(function (item, index) {
        const text = line(item);
        return '<button type="button" class="result-item" data-index="' + index + '"><strong>' + esc(text[0]) +
          '</strong><span class="cell-muted">' + esc(text[1]) + '</span></button>';
      }).join('')
      : '<p class="result-empty">' + empty + '</p>';
  }

  async function findDevices() {
    const store = App.currentStoreId();
    if (!store) return;
    const term = el('lay-device-search').value.trim();
    const params = new URLSearchParams({ store_id: store, kind: 'device', page: 1, page_size: 10 });
    if (term) params.set('search', term);
    const data = await App.api('/api/sales/options?' + params.toString());
    if (local.device || term !== el('lay-device-search').value.trim()) return;
    local.devices = data.devices;
    results(el('lay-device-results'), data.devices, 'Ningún equipo disponible coincide.', function (item) {
      return [item.title, [item.imei, deviceMeta(item), money(item.price)].filter(Boolean).join(' · ')];
    });
  }

  async function findPeople() {
    const term = el('lay-person-search').value.trim();
    const people = await App.api('/api/people?limit=10&store_id=' + (App.currentStoreId() || '') + (term ? '&search=' + encodeURIComponent(term) : ''));
    if (local.person || term !== el('lay-person-search').value.trim()) return;
    local.people = people;
    results(el('lay-person-results'), people, 'Sin coincidencias. Marca «Cliente nuevo» para registrarlo.', function (item) {
      return [item.full_name, [item.document_type + ' ' + item.document_number, item.phone].filter(Boolean).join(' · ')];
    });
  }

  async function openForm() {
    if (!App.currentStoreId()) {
      await App.fire({ icon: 'info', title: 'Selecciona una tienda', text: 'Elige la tienda donde está el equipo que vas a apartar.' });
      return;
    }
    resetForm();
    el('layaway-form').hidden = false;
    el('layaway-form').scrollIntoView({ behavior: 'smooth', block: 'start' });
    el('lay-device-search').focus({ preventScroll: true });
  }

  function closeForm() {
    el('layaway-form').hidden = true;
  }

  function collect() {
    if (!local.device) return { error: 'Busca y selecciona el equipo que se va a apartar.' };
    const body = { store_id: App.currentStoreId(), device_id: local.device.id };
    if (el('lay-new-person').checked) {
      const person = {
        document_type: el('lay-document-type').value,
        document_number: el('lay-document').value.trim(),
        first_name: el('lay-first-name').value.trim(),
        last_name: el('lay-last-name').value.trim(),
        phone: el('lay-phone').value.trim(),
      };
      if (!person.document_number || !person.first_name || !person.last_name) {
        return { error: 'Escribe el documento, los nombres y los apellidos del cliente.' };
      }
      body.person = person;
    } else if (local.person) {
      body.person_id = local.person.id;
    } else {
      return { error: 'Selecciona el cliente o marca «Cliente nuevo».' };
    }
    body.agreed_price = numberOf('lay-price');
    body.deposit_amount = numberOf('lay-deposit');
    if (!(body.agreed_price > 0)) return { error: 'Escribe en cuánto se vendió el equipo.' };
    if (!(body.deposit_amount > 0)) return { error: 'Escribe con cuánto se separa.' };
    if (el('lay-has-trade').checked) {
      body.trade_in_description = el('lay-trade-description').value.trim();
      body.trade_in_value = numberOf('lay-trade-value');
      if (!body.trade_in_description || !(body.trade_in_value > 0)) {
        return { error: 'Escribe qué equipo entrega el cliente y en cuánto se recibiría.' };
      }
    }
    if (balance() < 0) return { error: 'El abono y el equipo recibido superan el precio de venta.' };
    const payment = window.PaymentFields.read('lay-pay', body.deposit_amount);
    if (payment.error) return payment;
    body.notes = el('lay-notes').value.trim();
    return { body: Object.assign(body, payment) };
  }

  async function save() {
    if (local.saving) return;
    const data = collect();
    if (data.error) {
      await App.fire({ icon: 'warning', title: 'Revisa el apartado', text: data.error });
      return;
    }
    local.saving = true;
    App.loading('Registrando apartado…');
    try {
      const item = await App.api('/api/layaways', { method: 'POST', body: data.body });
      App.closeLoading();
      closeForm();
      load().catch(App.showError);
      const result = await App.fire({
        icon: 'success',
        title: 'Equipo apartado',
        html: '<p><strong>' + esc(item.number) + '</strong></p><p class="small muted">Separado hasta ' +
          esc(App.formatDateTime(item.expires_at)) + ' · Falta ' + money(item.balance) + '</p>',
        showCancelButton: true,
        confirmButtonText: 'Imprimir recibo',
        cancelButtonText: 'Cerrar',
        reverseButtons: true,
      });
      if (result.isConfirmed) window.open(item.receipt_path + '?auto=1', '_blank', 'noopener');
    } catch (error) {
      await App.showError(error);
    } finally {
      local.saving = false;
    }
  }

  // -----------------------------------------------------------------------
  // Acciones
  // -----------------------------------------------------------------------
  async function closeLayaway(item, action) {
    const voiding = action === 'void';
    const result = await App.formFire({
      icon: 'warning',
      title: voiding ? 'Anular por error de registro' : 'Cancelar apartado',
      html: '<p class="small">' + (voiding
        ? 'El abono de ' + money(item.deposit_amount) + ' sale de la caja de hoy y el cliente queda sin saldo. Úsalo solo si el apartado se registró mal.'
        : 'El equipo vuelve a estar disponible. No se devuelve dinero: ' + money(item.deposit_amount) + ' quedan como saldo para accesorios.') + '</p>',
      input: 'textarea',
      inputPlaceholder: 'Motivo',
      inputAttributes: { maxlength: '300', 'aria-label': 'Motivo' },
      showCancelButton: true,
      confirmButtonText: voiding ? 'Anular apartado' : 'Cancelar apartado',
      cancelButtonText: 'Volver',
      reverseButtons: true,
      inputValidator: function (value) {
        return String(value || '').trim().length < 5 ? 'Escribe el motivo (mínimo 5 caracteres).' : undefined;
      },
    }, function (value) {
      return App.api('/api/layaways/' + item.id + '/' + action, { method: 'POST', body: { reason: value.trim() } });
    });
    if (!result.isConfirmed) return;
    try {
      App.toast(voiding ? 'Apartado anulado.' : 'Apartado cancelado. El equipo ya está disponible.');
    } catch (error) {
      await App.showError(error);
    }
    await load();
  }

  function pick(container, items, apply) {
    el(container).addEventListener('click', function (event) {
      const button = event.target.closest('[data-index]');
      if (button) apply(items()[Number(button.getAttribute('data-index'))]);
    });
  }

  function bindEvents() {
    el('lay-pay-fields').innerHTML = window.PaymentFields.html('lay-pay');
    window.PaymentFields.bind('lay-pay');
    el('btn-layaways-refresh').addEventListener('click', function () { load().catch(App.showError); });
    el('btn-new-layaway').addEventListener('click', function () { openForm().catch(App.showError); });
    el('btn-cancel-layaway').addEventListener('click', closeForm);
    el('btn-save-layaway').addEventListener('click', function () { save().catch(App.showError); });
    el('layaway-status').addEventListener('change', function () { load().catch(App.showError); });
    el('layaway-search').addEventListener('input', App.debounce(function () { load().catch(App.showError); }, 300));

    const devices = function () { findDevices().catch(App.showError); };
    const people = function () { findPeople().catch(App.showError); };
    el('lay-device-search').addEventListener('input', App.debounce(devices, 300));
    el('lay-device-search').addEventListener('focus', devices);
    el('lay-person-search').addEventListener('input', App.debounce(people, 300));
    el('lay-person-search').addEventListener('focus', people);
    pick('lay-device-results', function () { return local.devices; }, function (device) {
      local.device = device;
      el('lay-price').value = device.price || '';
      renderDevice();
      updateBalance();
    });
    pick('lay-person-results', function () { return local.people; }, function (person) {
      local.person = person;
      renderPerson();
    });
    el('layaway-form').addEventListener('click', function (event) {
      const button = event.target.closest('[data-clear]');
      if (!button) return;
      if (button.getAttribute('data-clear') === 'device') {
        local.device = null;
        renderDevice();
        el('lay-device-search').focus();
      } else {
        local.person = null;
        renderPerson();
        el('lay-person-search').focus();
      }
    });
    ['lay-has-trade', 'lay-new-person'].forEach(function (id) { el(id).addEventListener('change', syncForm); });
    ['lay-price', 'lay-deposit', 'lay-trade-value'].forEach(function (id) { el(id).addEventListener('input', updateBalance); });

    el('layaways-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const item = local.items.find(function (row) { return row.id === Number(button.getAttribute('data-id')); });
      if (!item) return;
      const action = button.getAttribute('data-action');
      if (action === 'deliver' || action === 'credit') window.location.href = '/ventas?apartado=' + item.id;
      else closeLayaway(item, action).catch(App.showError);
    });
  }

  document.addEventListener('DOMContentLoaded', async function () {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('sales'))) return;
    try {
      await App.initStorePicker('page-store', function () {
        closeForm();
        load().catch(App.showError);
      });
      bindEvents();
      await load();
    } catch (error) {
      await App.showError(error);
    }
  });
})(window, document);
