/* Gestión de tiendas (superadministrador) */
(function (window, document) {
  'use strict';

  let stores = [];

  function renderCount() {
    const el = document.getElementById('stores-count');
    if (!el) return;
    el.textContent = stores.length + (stores.length === 1 ? ' tienda registrada' : ' tiendas registradas');
  }

  function renderTable() {
    const tbody = document.getElementById('stores-tbody');
    if (!tbody) return;

    if (!stores.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="empty-state"><strong>Sin tiendas</strong>Crea la primera tienda para comenzar.</td></tr>';
      renderCount();
      return;
    }

    tbody.innerHTML = stores
      .map(function (store) {
        const status = store.is_active
          ? '<span class="badge badge-active">Activa</span>'
          : '<span class="badge badge-inactive">Inactiva</span>';
        const freeInventory = store.inventory_without_expense
          ? '<span class="badge badge-warning">Activado</span><br>'
          : '';
        const contact = [store.phone, store.email].filter(Boolean).map(window.App.escapeHtml).join('<br>') || '<span class="muted">—</span>';
        return [
          '<tr>',
          '  <td><span class="cell-strong">' + window.App.escapeHtml(store.name) + '</span></td>',
          '  <td>' + freeInventory +
            '<button type="button" class="btn btn-ghost btn-sm" data-action="toggle-free-inventory" data-store-id="' + store.id + '">' +
            (store.inventory_without_expense ? 'Quitar' : 'Permitir') + '</button></td>',
          '  <td><span class="badge">' + window.App.escapeHtml(store.code) + '</span></td>',
          '  <td>' + contact + '</td>',
          '  <td>' + (store.address ? window.App.escapeHtml(store.address) : '<span class="muted">—</span>') + '</td>',
          '  <td>' + status + '</td>',
          '  <td class="cell-muted">' + window.App.formatDateTime(store.created_at, true) + '</td>',
          '  <td>',
          '    <div class="table-actions">',
          '      <button type="button" class="btn btn-ghost btn-sm" data-action="edit-store" data-store-id="' + store.id + '">Editar</button>',
          '      <button type="button" class="btn btn-ghost btn-sm" data-action="toggle-store" data-store-id="' + store.id + '">' + (store.is_active ? 'Desactivar' : 'Activar') + '</button>',
          '      <button type="button" class="btn btn-danger btn-sm" data-action="reset-store" data-store-id="' + store.id + '">Borrar inventario y ventas</button>',
          '      <button type="button" class="btn btn-danger btn-sm" data-action="delete-store" data-store-id="' + store.id + '">Eliminar</button>',
          '    </div>',
          '  </td>',
          '</tr>',
        ].join('');
      })
      .join('');
    renderCount();
  }

  async function loadStores() {
    try {
      stores = await window.App.api('/api/stores?include_inactive=true');
      renderTable();
    } catch (error) {
      await window.App.showError(error);
    }
  }

  function storeForm(store) {
    const editing = !!store;
    const value = function (field) {
      return editing && store[field] != null ? window.App.escapeHtml(store[field]) : '';
    };
    return [
      '<div class="form-grid">',
      '  <div class="form-group span-2">',
      '    <label for="store-name">Nombre de la tienda <span class="required">*</span></label>',
      '    <input type="text" id="store-name" maxlength="120" value="' + value('name') + '" placeholder="Monster Centro">',
      '  </div>',
      '  <div class="form-group">',
      '    <label for="store-code">Código <span class="required">*</span></label>',
      '    <input type="text" id="store-code" maxlength="10" value="' + value('code') + '" placeholder="CEN" ' + (editing ? 'disabled' : '') + ' style="text-transform: uppercase;">',
      '    <span class="form-hint">2 a 10 letras/números. Prefijo del comprobante.</span>',
      '  </div>',
      '  <div class="form-group">',
      '    <label for="store-phone">Teléfono</label>',
      '    <input type="tel" id="store-phone" maxlength="30" value="' + value('phone') + '" placeholder="3101110001">',
      '  </div>',
      '  <div class="form-group span-2">',
      '    <label for="store-address">Dirección</label>',
      '    <input type="text" id="store-address" maxlength="200" value="' + value('address') + '" placeholder="Calle 10 # 5-20">',
      '  </div>',
      '  <div class="form-group span-2">',
      '    <label for="store-email">Correo</label>',
      '    <input type="email" id="store-email" maxlength="150" value="' + value('email') + '" placeholder="tienda@dominio.com">',
      '  </div>',
      editing
        ? [
            '  <div class="form-group span-2 checkbox-row">',
            '    <input type="checkbox" id="store-active" ' + (store.is_active ? 'checked' : '') + '>',
            '    <label for="store-active">Tienda activa</label>',
            '  </div>',
          ].join('')
        : '',
      '</div>',
    ].join('');
  }

  async function openStoreModal(store) {
    const editing = !!store;
    const result = await window.App.formFire({
      title: editing ? 'Editar tienda' : 'Nueva tienda',
      html: storeForm(store),
      width: 620,
      showCancelButton: true,
      confirmButtonText: editing ? 'Guardar cambios' : 'Crear tienda',
      cancelButtonText: 'Cancelar',
      focusConfirm: false,
      didOpen: function () {
        const name = document.getElementById('store-name');
        if (name) name.focus();
      },
      preConfirm: function () {
        const name = document.getElementById('store-name').value.trim();
        const code = document.getElementById('store-code').value.trim().toUpperCase();
        const phone = document.getElementById('store-phone').value.trim();
        const address = document.getElementById('store-address').value.trim();
        const email = document.getElementById('store-email').value.trim();

        if (name.length < 2) {
          window.Swal.showValidationMessage('Escribe el nombre de la tienda.');
          return false;
        }
        if (!editing && !/^[A-Z0-9]{2,10}$/.test(code)) {
          window.Swal.showValidationMessage('El código debe tener entre 2 y 10 letras o números.');
          return false;
        }
        if (phone && !/^[0-9+\-\s()]{7,30}$/.test(phone)) {
          window.Swal.showValidationMessage('El teléfono no es válido.');
          return false;
        }
        if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
          window.Swal.showValidationMessage('El correo no es válido.');
          return false;
        }

        const payload = { name: name, phone: phone, address: address, email: email };
        if (!editing) payload.code = code;
        if (editing) payload.is_active = document.getElementById('store-active').checked;
        return payload;
      },
    }, function (value) {
      if (editing) {
        return window.App.api('/api/stores/' + store.id, { method: 'PUT', body: value });
      } else {
        return window.App.api('/api/stores', { method: 'POST', body: value });
      }
    });

    if (!result.isConfirmed || !result.value) return;

    try {
      window.App.toast(editing ? 'Tienda actualizada.' : 'Tienda creada.', 'success');
      await loadStores();
    } catch (error) {
      window.App.closeLoading();
      await window.App.showError(error);
    }
  }

  async function toggleStore(store) {
    const action = store.is_active ? 'desactivar' : 'activar';
    const confirmed = await window.App.confirm({
      title: (store.is_active ? 'Desactivar' : 'Activar') + ' tienda',
      text:
        '¿Seguro que quieres ' + action + ' "' + store.name + '"? ' +
        (store.is_active
          ? 'Los usuarios de esa tienda no podrán iniciar sesión y no aparecerá en selectores.'
          : 'La tienda volverá a estar disponible.'),
      confirmText: store.is_active ? 'Sí, desactivar' : 'Sí, activar',
      icon: 'warning',
    });
    if (!confirmed) return;

    try {
      await window.App.api('/api/stores/' + store.id, {
        method: 'PUT',
        body: { is_active: !store.is_active },
      });
      window.App.toast('Tienda ' + (store.is_active ? 'desactivada' : 'activada') + '.', 'success');
      await loadStores();
    } catch (error) {
      await window.App.showError(error);
    }
  }

  /* Mientras está activo, lo que registre la tienda no se descuenta del plante. */
  async function toggleFreeInventory(store) {
    const active = store.inventory_without_expense;
    const confirmed = await window.App.confirm({
      title: active ? 'Quitar inventario sin gasto' : 'Permitir inventario sin gasto',
      text: active
        ? 'Los equipos y accesorios que "' + store.name + '" registre desde ahora volverán a contar como gasto. Lo que ya registró sin gasto queda igual.'
        : 'Los equipos y accesorios que registre cualquier usuario de "' + store.name + '" no contarán como gasto hasta que lo quites. Las compras de usados sí siguen contando.',
      confirmText: active ? 'Sí, quitar' : 'Sí, permitir',
      icon: 'warning',
    });
    if (!confirmed) return;

    try {
      await window.App.api('/api/stores/' + store.id, {
        method: 'PUT',
        body: { inventory_without_expense: !active },
      });
      window.App.toast(active ? 'La tienda vuelve a registrar gasto.' : 'La tienda ya puede registrar sin gasto.', 'success');
      await loadStores();
    } catch (error) {
      await window.App.showError(error);
    }
  }

  async function deleteStore(store) {
    const confirmed = await window.App.confirm({
      title: 'Eliminar tienda',
      text:
        'Se ocultará "' + store.name + '" y se conservará el historial. ' +
        'Solo es posible si no tiene usuarios activos ni dispositivos registrados.',
      confirmText: 'Sí, eliminar',
      icon: 'warning',
    });
    if (!confirmed) return;

    try {
      await window.App.api('/api/stores/' + store.id, { method: 'DELETE' });
      window.App.toast('Tienda eliminada.', 'success');
      await loadStores();
    } catch (error) {
      await window.App.showError(error);
    }
  }

  function resetSummary(preview) {
    const counts = preview.counts;
    const rows = [
      ['Equipos en inventario', counts.devices],
      ['Unidades de accesorios', counts.accessory_units],
      ['Ventas', counts.sales],
      ['Compras de usados y mercancía', counts.purchases],
      ['Apartados', counts.layaways],
      ['Garantías', counts.warranties],
      ['Arreglos de equipos de la tienda', counts.repairs],
      ['Préstamos', counts.loans],
      ['Deudas de esos equipos y mercancía', counts.debts],
      ['Días de caja', counts.cash_days],
    ].filter(function (row) { return row[1] > 0; });
    const list = rows.length
      ? '<ul style="text-align:left;margin:12px 0;padding-left:20px">' + rows.map(function (row) {
          return '<li>' + row[0] + ': <strong>' + Number(row[1]).toLocaleString('es-CO') + '</strong></li>';
        }).join('') + '</ul>'
      : '<p>Esta tienda no tiene inventario ni ventas registradas.</p>';
    return '<p>Se borrará de <strong>' + window.App.escapeHtml(preview.store.name) + '</strong>:</p>' + list +
      '<p>No se tocan los usuarios, los clientes, el catálogo, los gastos ni las otras tiendas.</p>';
  }

  /* Tres ventanas seguidas: cancelar en cualquiera no borra nada. */
  async function resetStore(store) {
    let preview;
    try {
      preview = await window.App.api('/api/stores/' + store.id + '/reset-preview');
    } catch (error) {
      await window.App.showError(error);
      return;
    }
    if (preview.open_transfers > 0) {
      await window.App.fire({
        icon: 'info',
        title: 'Hay préstamos abiertos',
        text: '"' + store.name + '" tiene préstamos abiertos con otra tienda. Ciérralos en Préstamos antes de borrar.',
        confirmButtonText: 'Entendido',
      });
      return;
    }

    const name = window.App.escapeHtml(store.name);
    const steps = [
      { title: 'Borrar inventario y ventas', html: resetSummary(preview) },
      {
        title: '¿Seguro que quieres borrar?',
        html: '<p>Lo que se borre de <strong>' + name + '</strong> no se puede recuperar desde MONSTER.</p>',
      },
      {
        title: 'Última confirmación',
        html: '<p>Al aceptar se borra ahora mismo todo el inventario y el historial de ventas de <strong>' + name + '</strong>.</p>',
      },
    ];
    for (let index = 0; index < steps.length; index += 1) {
      const result = await window.App.fire({
        icon: 'warning',
        title: steps[index].title,
        html: steps[index].html,
        showCancelButton: true,
        confirmButtonText: 'Aceptar (' + (index + 1) + ' de ' + steps.length + ')',
        cancelButtonText: 'Cancelar',
        reverseButtons: true,
        focusCancel: true,
      });
      if (!result || !result.isConfirmed) return;
    }

    window.App.loading('Borrando datos de la tienda…');
    try {
      await window.App.api('/api/stores/' + store.id + '/reset', {
        method: 'POST',
        body: { confirmations: steps.length },
      });
      window.App.closeLoading();
      window.App.toast('Inventario y ventas borrados.', 'success');
      await loadStores();
    } catch (error) {
      window.App.closeLoading();
      await window.App.showError(error);
    }
  }

  function bindTable() {
    const tbody = document.getElementById('stores-tbody');
    if (!tbody) return;
    tbody.addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const id = Number(button.getAttribute('data-store-id'));
      const store = stores.find(function (item) { return item.id === id; });
      if (!store) return;

      const action = button.getAttribute('data-action');
      if (action === 'edit-store') openStoreModal(store);
      if (action === 'toggle-store') toggleStore(store);
      if (action === 'toggle-free-inventory') toggleFreeInventory(store);
      if (action === 'reset-store') resetStore(store);
      if (action === 'delete-store') deleteStore(store);
    });
  }

  async function boot() {
    const session = await window.App.initShell();
    if (!session) return;
    if (!(await window.App.guard('stores'))) return;

    bindTable();
    const newButton = document.getElementById('btn-new-store');
    if (newButton) newButton.addEventListener('click', function () { openStoreModal(null); });
    const refresh = document.getElementById('btn-refresh-stores');
    if (refresh) refresh.addEventListener('click', loadStores);

    await loadStores();
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
