/*
 * MONSTER - Gestión de Proveedores.
 * Permite registrar proveedores con todos sus datos, consultarlos, editarlos
 * y ver el saldo pendiente que se le debe a cada uno.
 */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    suppliers: [],
    loading: false,
    saving: false,
    editingId: null,
  };

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const node = el(id);
    if (node) node.textContent = value;
  }

  function money(value) {
    return App.formatMoney(value);
  }

  function withStore(path) {
    const storeId = App.currentStoreId();
    if (!storeId) return path;
    return path + (path.indexOf('?') === -1 ? '?' : '&') + 'store_id=' + encodeURIComponent(storeId);
  }

  function getInitials(name) {
    if (!name) return 'PR';
    const parts = name.trim().split(/\s+/);
    if (parts.length === 1) return parts[0].substring(0, 2).toUpperCase();
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }

  function warn(title, text) {
    return App.fire({ icon: 'warning', title: title, text: text });
  }

  // -----------------------------------------------------------------------
  // Carga de Datos
  // -----------------------------------------------------------------------
  async function loadSuppliers() {
    local.loading = true;
    try {
      // Carga proveedores combinados con su balance de deuda
      local.suppliers = await App.api(withStore('/api/debts/by-supplier?all=1'));
      renderStats();
      renderSuppliersList();
    } catch (error) {
      await App.showError(error);
    } finally {
      local.loading = false;
    }
  }

  function renderStats() {
    const totalCount = local.suppliers.length;
    const owingList = local.suppliers.filter(function (s) { return Number(s.balance || 0) > 0; });
    const totalBalance = local.suppliers.reduce(function (sum, s) { return sum + Number(s.balance || 0); }, 0);

    setText('stat-suppliers-total', String(totalCount));
    setText('stat-suppliers-owing', String(owingList.length));
    setText('stat-suppliers-balance', money(totalBalance));
    setText('suppliers-count', totalCount + (totalCount === 1 ? ' proveedor' : ' proveedores'));
  }

  function renderSuppliersList() {
    const container = el('suppliers-list');
    if (!container) return;

    const search = (el('supplier-search') ? el('supplier-search').value : '').trim().toLowerCase();
    let items = local.suppliers || [];

    if (search) {
      items = items.filter(function (s) {
        const name = (s.creditor_name || s.full_name || '').toLowerCase();
        const doc = (s.document_number || '').toLowerCase();
        const phone = (s.phone || '').toLowerCase();
        return name.includes(search) || doc.includes(search) || phone.includes(search);
      });
    }

    if (!items.length) {
      container.innerHTML =
        '<div class="empty-state">' +
          '<strong>No se encontraron proveedores</strong>' +
          '<p>' + (search ? 'No hay proveedores que coincidan con la búsqueda.' : 'Aún no tienes proveedores guardados. Agrega uno con "+ Nuevo proveedor".') + '</p>' +
        '</div>';
      return;
    }

    container.innerHTML =
      '<div class="supplier-grid">' +
        items.map(function (s) {
          const supplierId = s.creditor_person_id || s.id;
          const name = s.creditor_name || s.full_name || 'Proveedor';
          const docType = s.document_type || 'NIT';
          const docNum = s.document_number ? docType + ' ' + s.document_number : 'Sin documento';
          const balance = Number(s.balance || 0);
          const total = Number(s.total_amount || 0);
          const paid = Number(s.paid_amount || 0);
          const activeCount = Number(s.active_count || 0);
          const debtCount = Number(s.debt_count || 0);

          return (
            '<div class="supplier-card" data-id="' + supplierId + '">' +
              '<div class="supplier-card-head">' +
                '<div class="supplier-info">' +
                  '<div class="supplier-avatar">' + getInitials(name) + '</div>' +
                  '<div class="supplier-titles">' +
                    '<strong>' + App.escapeHtml(name) + '</strong>' +
                    '<span>' + App.escapeHtml(docNum) + '</span>' +
                  '</div>' +
                '</div>' +
                '<span class="badge ' + (balance > 0 ? 'badge-warning' : 'badge-active') + '">' +
                  (balance > 0 ? activeCount + (activeCount === 1 ? ' deuda activa' : ' deudas activas') : 'Al día') +
                '</span>' +
              '</div>' +

              '<div class="supplier-debt-box">' +
                '<span class="supplier-debt-label">Saldo por pagar:</span>' +
                '<span class="supplier-debt-val ' + (balance > 0 ? 'has-debt' : 'clean') + '">' +
                  money(balance) +
                '</span>' +
              '</div>' +

              '<div class="supplier-details-row">' +
                (s.phone
                  ? '<div>📞 <strong>Tel:</strong> <a href="tel:' + App.escapeHtml(s.phone) + '">' + App.escapeHtml(s.phone) + '</a></div>'
                  : '') +
                (s.email
                  ? '<div>✉️ <strong>Email:</strong> ' + App.escapeHtml(s.email) + '</div>'
                  : '') +
                (s.address
                  ? '<div>📍 <strong>Dir:</strong> ' + App.escapeHtml(s.address) + '</div>'
                  : '') +
                (s.notes
                  ? '<div>📝 <strong>Notas:</strong> ' + App.escapeHtml(s.notes) + '</div>'
                  : '') +
                '<div class="mt-1 small muted">' +
                  'Total compras/deudas: ' + money(total) + ' · Abonado: ' + money(paid) + ' (' + debtCount + ' reg.)' +
                '</div>' +
              '</div>' +

              '<div class="supplier-card-actions">' +
                '<a class="btn btn-ghost btn-sm" href="/deudas?filter_supplier=' + supplierId + '">Ver deudas</a>' +
                '<a class="btn btn-primary btn-sm" href="/deudas?new_debt_supplier=' + supplierId + '">+ Deuda</a>' +
                '<button class="btn btn-ghost btn-sm" type="button" data-action="edit" data-id="' + supplierId + '">Editar</button>' +
                (balance <= 0
                  ? '<button class="btn btn-danger btn-sm" type="button" data-action="delete" data-id="' + supplierId + '">Eliminar</button>'
                  : '') +
              '</div>' +
            '</div>'
          );
        }).join('') +
      '</div>';
  }

  // -----------------------------------------------------------------------
  // Formulario de Proveedores
  // -----------------------------------------------------------------------
  function openForm(supplierToEdit) {
    const card = el('supplier-form-card');
    if (!card) return;
    card.hidden = false;

    if (supplierToEdit) {
      local.editingId = supplierToEdit.creditor_person_id || supplierToEdit.id;
      setText('supplier-form-title', 'Editar Proveedor');
      el('sup-id').value = String(local.editingId);
      el('sup-doc-type').value = supplierToEdit.document_type || 'NIT';
      el('sup-doc-num').value = supplierToEdit.document_number || '';
      el('sup-name').value = supplierToEdit.creditor_name || supplierToEdit.full_name || '';
      el('sup-phone').value = supplierToEdit.phone || '';
      el('sup-email').value = supplierToEdit.email || '';
      el('sup-address').value = supplierToEdit.address || '';
      el('sup-notes').value = supplierToEdit.notes || '';
    } else {
      local.editingId = null;
      setText('supplier-form-title', 'Nuevo Proveedor');
      el('sup-id').value = '';
      el('sup-doc-type').value = 'NIT';
      el('sup-doc-num').value = '';
      el('sup-name').value = '';
      el('sup-phone').value = '';
      el('sup-email').value = '';
      el('sup-address').value = '';
      el('sup-notes').value = '';
    }

    card.scrollIntoView({ behavior: 'smooth', block: 'start' });
    setTimeout(function () {
      const input = el('sup-doc-num');
      if (input) input.focus();
    }, 120);
  }

  function closeForm() {
    const card = el('supplier-form-card');
    if (card) card.hidden = true;
    local.editingId = null;
  }

  async function saveSupplier() {
    if (local.saving) return;

    const docType = el('sup-doc-type').value;
    const docNum = el('sup-doc-num').value.trim();
    const name = el('sup-name').value.trim();
    const phone = el('sup-phone').value.trim();
    const email = el('sup-email').value.trim();
    const address = el('sup-address').value.trim();
    const notes = el('sup-notes').value.trim();

    if (!docNum) {
      await warn('Falta documento', 'Escribe el número de documento o NIT del proveedor.');
      el('sup-doc-num').focus();
      return;
    }
    if (!name) {
      await warn('Falta nombre', 'Escribe el nombre o razón social del proveedor.');
      el('sup-name').focus();
      return;
    }

    const payload = {
      document_type: docType,
      document_number: docNum,
      first_name: name,
      last_name: '',
      phone: phone || null,
      email: email || null,
      address: address || null,
      notes: notes || null,
      is_supplier: true,
      is_customer: false,
    };

    local.saving = true;
    el('btn-save-supplier').disabled = true;
    App.loading('Guardando proveedor…');

    try {
      if (local.editingId) {
        await App.api('/api/people/' + local.editingId, {
          method: 'PUT',
          body: payload,
        });
        App.toast('Proveedor actualizado con éxito.');
      } else {
        await App.api('/api/people', {
          method: 'POST',
          body: payload,
        });
        App.toast('Proveedor guardado con éxito.');
      }
      closeForm();
      await loadSuppliers();
    } catch (error) {
      await App.showError(error);
    } finally {
      local.saving = false;
      el('btn-save-supplier').disabled = false;
      App.closeLoading();
    }
  }

  async function deleteSupplier(supplierId) {
    const supplier = (local.suppliers || []).find(function (s) {
      return String(s.creditor_person_id || s.id) === String(supplierId);
    });
    const name = supplier ? (supplier.creditor_name || supplier.full_name) : 'este proveedor';

    const confirmed = await App.confirm({
      title: '¿Eliminar proveedor?',
      text: '¿Estás seguro de que deseas eliminar a ' + name + '? Esta acción solo se permite si el proveedor no tiene deudas pendientes con saldo.',
      confirmText: 'Sí, eliminar',
      cancelText: 'Cancelar',
      icon: 'warning',
    });
    if (!confirmed) return;

    App.loading('Eliminando proveedor…');
    try {
      await App.api('/api/people/' + supplierId, { method: 'DELETE' });
      App.toast('Proveedor eliminado.');
      await loadSuppliers();
    } catch (error) {
      await App.showError(error);
    } finally {
      App.closeLoading();
    }
  }

  function bindEvents() {
    el('btn-suppliers-refresh').addEventListener('click', function () {
      loadSuppliers().catch(App.showError);
    });
    // El CSP bloquea onsubmit en línea: Enter no debe recargar la página.
    const supplierForm = el('supplier-form');
    if (supplierForm) supplierForm.addEventListener('submit', function (event) { event.preventDefault(); });
    el('btn-open-supplier-form').addEventListener('click', function () {
      openForm(null);
    });
    el('btn-cancel-supplier').addEventListener('click', closeForm);
    el('btn-cancel-supplier-top').addEventListener('click', closeForm);
    el('btn-save-supplier').addEventListener('click', saveSupplier);

    el('supplier-search').addEventListener('input', App.debounce(function () {
      renderSuppliersList();
    }, 200));

    el('suppliers-list').addEventListener('click', function (event) {
      const btn = event.target.closest('[data-action]');
      if (!btn) return;
      const action = btn.getAttribute('data-action');
      const id = btn.getAttribute('data-id');

      if (action === 'edit') {
        const found = (local.suppliers || []).find(function (s) {
          return String(s.creditor_person_id || s.id) === String(id);
        });
        if (found) openForm(found);
      } else if (action === 'delete') {
        deleteSupplier(id);
      }
    });
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard(['suppliers', 'debts', 'purchases']))) return;

    bindEvents();
    try {
      await App.initStorePicker('page-store', function () {
        loadSuppliers().catch(App.showError);
      });
      await loadSuppliers();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
