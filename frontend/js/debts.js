/*
 * MONSTER - Deudas y Gestión de Proveedores.
 * Permite administrar proveedores, relacionar cada deuda con un proveedor,
 * consultar el total adeudado general y cuánto se debe a cada proveedor.
 */
(function (window, document) {
  'use strict';

  const local = {
    currentTab: 'debts',
    debts: [],
    summary: null,
    pending: [],
    target: 'device',
    people: [],             // Todos los proveedores guardados (con datos de deuda)
    suppliersSummary: [],   // Desglose de deudas agrupadas por proveedor
    filterSupplierId: null, // Filtro activo por proveedor ID
    filterSupplierName: null, // Filtro activo por proveedor Nombre
    devices: [],
    products: [],
    formLoaded: false,
    saving: false,
    savingSupplier: false,
    editingSupplierId: null,
  };

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const node = el(id);
    if (node) node.textContent = value;
  }

  function withStore(path) {
    const storeId = App.currentStoreId();
    if (!storeId) return path;
    return path + (path.indexOf('?') === -1 ? '?' : '&') + 'store_id=' + encodeURIComponent(storeId);
  }

  function money(value) {
    return App.formatMoney(value);
  }

  function debtTitle(debt) {
    if (debt.device && debt.device.title) return debt.device.title;
    if (debt.product && debt.product.title) return debt.product.title;
    return debt.description || 'Objeto sin descripción';
  }

  function debtMeta(debt) {
    if (debt.device) {
      return 'IMEI ' + (debt.device.imei || '—');
    }
    if (debt.product) {
      return 'SKU ' + (debt.product.sku || '—') + (debt.product.barcode ? ' · ' + debt.product.barcode : '');
    }
    return 'Objeto libre';
  }

  function statusLabel(debt) {
    if (debt.status === 'pagada') return 'Pagada';
    if (debt.overdue) return 'Vencida';
    return 'Pendiente';
  }

  function statusClass(debt) {
    if (debt.status === 'pagada') return 'debt-badge-pagada';
    if (debt.overdue) return 'debt-badge-vencida';
    return 'debt-badge-pendiente';
  }

  function getInitials(name) {
    if (!name) return 'PR';
    const parts = name.trim().split(/\s+/);
    if (parts.length === 1) return parts[0].substring(0, 2).toUpperCase();
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }

  // -----------------------------------------------------------------------
  // Pestañas Principales (Deudas | Proveedores | Cuadre Pendientes)
  // -----------------------------------------------------------------------
  function switchTab(name) {
    local.currentTab = name;
    document.querySelectorAll('[data-main-tab]').forEach(function (button) {
      const active = button.getAttribute('data-main-tab') === name;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    ['debts', 'suppliers', 'closings'].forEach(function (tab) {
      const panel = el('tab-panel-' + tab);
      if (panel) panel.hidden = tab !== name;
    });

    const url = new URL(window.location.href);
    if (name === 'debts') {
      url.searchParams.delete('tab');
    } else {
      url.searchParams.set('tab', name);
    }
    window.history.replaceState({}, '', url.toString());

    if (name === 'suppliers') {
      renderSuppliersList();
    }
  }

  // -----------------------------------------------------------------------
  // Resumen General (Hero): ¿Cuánto debo en total?
  // -----------------------------------------------------------------------
  function renderSummary() {
    const summary = local.summary || {};
    setText('debt-total-balance', money(summary.balance));
    setText(
      'debt-total-hint',
      (summary.debt_count || 0) + ' deudas registradas · ' +
        (summary.active_count || 0) + ' con saldo pendiente por pagar'
    );
    setText('debt-active-count', String(summary.active_count || 0));
    setText('debt-total-paid', money(summary.paid_amount));
    const overdue = summary.overdue_count || 0;
    setText('debt-overdue-count', String(overdue));
    const overdueNode = el('debt-overdue-count');
    if (overdueNode) overdueNode.classList.toggle('is-alert', overdue > 0);
    setText('debt-paid-count', String(summary.paid_count || 0));
  }

  // -----------------------------------------------------------------------
  // Desglose por Proveedor: ¿Cuánto le debo a cada uno?
  // -----------------------------------------------------------------------
  function renderSupplierBreakdown() {
    const container = el('supplier-breakdown-list');
    if (!container) return;

    const list = (local.suppliersSummary || []).filter(function (s) {
      return Number(s.balance || 0) > 0 || Number(s.debt_count || 0) > 0;
    });

    const activeOwing = list.filter(function (s) { return Number(s.balance || 0) > 0; });
    setText(
      'supplier-breakdown-count',
      activeOwing.length + (activeOwing.length === 1 ? ' proveedor con saldo' : ' proveedores con saldo')
    );

    if (!list.length) {
      container.innerHTML =
        '<div class="empty-state">' +
          '<strong>Sin deudas pendientes con proveedores</strong>' +
          '<p>Actualmente no debes dinero a ningún proveedor. Cuando registres una deuda o compra a crédito aparecerá aquí.</p>' +
        '</div>';
      return;
    }

    container.innerHTML =
      '<div class="table-wrap"><table>' +
        '<thead>' +
          '<tr>' +
            '<th>Proveedor</th>' +
            '<th>Documento</th>' +
            '<th>Teléfono</th>' +
            '<th class="text-right">Total Deuda</th>' +
            '<th class="text-right">Total Abonado</th>' +
            '<th class="text-right">Saldo que debo</th>' +
            '<th class="text-right">Acciones</th>' +
          '</tr>' +
        '</thead>' +
        '<tbody>' +
          list.map(function (s) {
            const balance = Number(s.balance || 0);
            const total = Number(s.total_amount || 0);
            const paid = Number(s.paid_amount || 0);
            const phoneStr = s.phone
              ? '<a href="tel:' + App.escapeHtml(s.phone) + '">' + App.escapeHtml(s.phone) + '</a>'
              : '<span class="muted">—</span>';
            const docStr = s.document_number
              ? App.escapeHtml((s.document_type || 'NIT') + ' ' + s.document_number)
              : '<span class="muted">Sin registrar</span>';
            const activeDeudas = s.active_count === 1 ? '1 activa' : (s.active_count || 0) + ' activas';

            return (
              '<tr>' +
                '<td>' +
                  '<strong>' + App.escapeHtml(s.creditor_name) + '</strong>' +
                  '<br><span class="cell-muted">' + activeDeudas + ' · ' + (s.debt_count || 0) + ' en total</span>' +
                '</td>' +
                '<td class="cell-nowrap">' + docStr + '</td>' +
                '<td class="cell-nowrap">' + phoneStr + '</td>' +
                '<td class="text-right mono">' + money(total) + '</td>' +
                '<td class="text-right mono text-success">' + money(paid) + '</td>' +
                '<td class="text-right mono">' +
                  '<strong style="font-size: 15px; color: ' + (balance > 0 ? '#f87171' : '#34d399') + ';">' +
                    money(balance) +
                  '</strong>' +
                '</td>' +
                '<td class="text-right">' +
                  '<div style="display: inline-flex; gap: 4px; justify-content: flex-end;">' +
                    '<button class="btn btn-ghost btn-sm" type="button" data-breakdown-action="filter" ' +
                      'data-id="' + (s.creditor_person_id || '') + '" ' +
                      'data-name="' + App.escapeHtml(s.creditor_name) + '">Ver deudas</button>' +
                    '<button class="btn btn-primary btn-sm" type="button" data-breakdown-action="add-debt" ' +
                      'data-id="' + (s.creditor_person_id || '') + '" ' +
                      'data-name="' + App.escapeHtml(s.creditor_name) + '">+ Deuda</button>' +
                  '</div>' +
                '</td>' +
              '</tr>'
            );
          }).join('') +
        '</tbody>' +
      '</table></div>';
  }

  // -----------------------------------------------------------------------
  // Pestaña Proveedores: Listado, Formulario, Búsqueda y Edición
  // -----------------------------------------------------------------------
  function renderSuppliersList() {
    const container = el('suppliers-list');
    if (!container) return;

    const search = (el('supplier-search') ? el('supplier-search').value : '').trim().toLowerCase();
    let items = local.people || [];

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
          '<p>' + (search ? 'No hay coincidencias con tu búsqueda.' : 'Aún no tienes proveedores guardados. Agrega uno con "+ Nuevo proveedor".') + '</p>' +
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
            '<div class="supplier-card" data-supplier-id="' + supplierId + '">' +
              '<div class="supplier-card-head">' +
                '<div class="supplier-info">' +
                  '<div class="supplier-avatar">' + getInitials(name) + '</div>' +
                  '<div class="supplier-titles">' +
                    '<strong>' + App.escapeHtml(name) + '</strong>' +
                    '<span>' + App.escapeHtml(docNum) + '</span>' +
                  '</div>' +
                '</div>' +
                '<span class="badge ' + (balance > 0 ? 'debt-badge-pendiente' : 'debt-badge-pagada') + '">' +
                  (balance > 0 ? activeCount + (activeCount === 1 ? ' deuda activa' : ' deudas activas') : 'Al día') +
                '</span>' +
              '</div>' +

              '<div class="supplier-debt-box">' +
                '<span class="supplier-debt-label">Saldo adeudado:</span>' +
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
                  'Compras/Deudas: ' + money(total) + ' · Abonado: ' + money(paid) + ' (' + debtCount + ' reg.)' +
                '</div>' +
              '</div>' +

              '<div class="supplier-card-actions">' +
                '<button class="btn btn-ghost btn-sm" type="button" data-supplier-action="view-debts" data-id="' + supplierId + '" data-name="' + App.escapeHtml(name) + '">Ver deudas</button>' +
                '<button class="btn btn-primary btn-sm" type="button" data-supplier-action="add-debt" data-id="' + supplierId + '" data-name="' + App.escapeHtml(name) + '">+ Deuda</button>' +
                '<button class="btn btn-ghost btn-sm" type="button" data-supplier-action="edit" data-id="' + supplierId + '">Editar</button>' +
                (balance <= 0
                  ? '<button class="btn btn-danger btn-sm" type="button" data-supplier-action="delete" data-id="' + supplierId + '">Eliminar</button>'
                  : '') +
              '</div>' +
            '</div>'
          );
        }).join('') +
      '</div>';
  }

  function openSupplierForm(supplierToEdit) {
    const card = el('supplier-form-card');
    if (!card) return;
    card.hidden = false;

    if (supplierToEdit) {
      local.editingSupplierId = supplierToEdit.creditor_person_id || supplierToEdit.id;
      setText('supplier-form-title', 'Editar Proveedor');
      el('sup-id').value = String(local.editingSupplierId);
      el('sup-doc-type').value = supplierToEdit.document_type || 'NIT';
      el('sup-doc-num').value = supplierToEdit.document_number || '';
      el('sup-name').value = supplierToEdit.creditor_name || supplierToEdit.full_name || '';
      el('sup-phone').value = supplierToEdit.phone || '';
      el('sup-email').value = supplierToEdit.email || '';
      el('sup-address').value = supplierToEdit.address || '';
      el('sup-notes').value = supplierToEdit.notes || '';
    } else {
      local.editingSupplierId = null;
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

  function closeSupplierForm() {
    const card = el('supplier-form-card');
    if (card) card.hidden = true;
    local.editingSupplierId = null;
  }

  async function saveSupplier() {
    if (local.savingSupplier) return;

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

    local.savingSupplier = true;
    el('btn-save-supplier').disabled = true;
    App.loading('Guardando proveedor…');

    try {
      if (local.editingSupplierId) {
        await App.api('/api/people/' + local.editingSupplierId, {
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

      closeSupplierForm();
      await loadSuppliers();
      await loadSuppliersSummary();
    } catch (error) {
      await App.showError(error);
    } finally {
      local.savingSupplier = false;
      el('btn-save-supplier').disabled = false;
      App.closeLoading();
    }
  }

  async function deleteSupplier(supplierId) {
    const supplier = (local.people || []).find(function (s) {
      return String(s.creditor_person_id || s.id) === String(supplierId);
    });
    const name = supplier ? (supplier.creditor_name || supplier.full_name) : 'este proveedor';

    const confirmed = await App.confirm({
      title: '¿Eliminar proveedor?',
      text: '¿Estás seguro de que deseas eliminar a ' + name + '? Solo se puede eliminar si no tiene deudas pendientes con saldo.',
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
      await loadSuppliersSummary();
    } catch (error) {
      await App.showError(error);
    } finally {
      App.closeLoading();
    }
  }

  // Creación rápida de proveedor desde el formulario de deudas
  async function quickCreateSupplier() {
    const result = await App.fire({
      title: 'Registrar nuevo proveedor',
      html:
        '<div class="form-group">' +
          '<label for="qsup-doc-type">Tipo de documento</label>' +
          '<select id="qsup-doc-type">' +
            '<option value="NIT">NIT</option>' +
            '<option value="CC" selected>Cédula de Ciudadanía (CC)</option>' +
            '<option value="CE">Cédula de Extranjería (CE)</option>' +
          '</select>' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="qsup-doc-num">Número de documento / NIT</label>' +
          '<input type="text" id="qsup-doc-num" placeholder="Ej. 901234567 o 1098765432">' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="qsup-name">Nombre o Razón Social</label>' +
          '<input type="text" id="qsup-name" placeholder="Ej. Mayorista Tech SAS o Carlos Pérez">' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="qsup-phone">Teléfono / Celular (opcional)</label>' +
          '<input type="tel" id="qsup-phone" placeholder="Ej. 3001234567">' +
        '</div>',
      showCancelButton: true,
      confirmButtonText: 'Guardar y Seleccionar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const input = document.getElementById('qsup-name');
        if (input) input.focus();
      },
      preConfirm: function () {
        const docNum = (document.getElementById('qsup-doc-num').value || '').trim();
        const name = (document.getElementById('qsup-name').value || '').trim();
        if (!docNum) {
          window.Swal.showValidationMessage('Ingresa el número de documento o NIT.');
          return false;
        }
        if (!name) {
          window.Swal.showValidationMessage('Ingresa el nombre o razón social del proveedor.');
          return false;
        }
        return {
          document_type: document.getElementById('qsup-doc-type').value,
          document_number: docNum,
          first_name: name,
          last_name: '',
          phone: (document.getElementById('qsup-phone').value || '').trim() || null,
        };
      },
    });

    if (!result || !result.isConfirmed) return;

    App.loading('Guardando proveedor…');
    try {
      const created = await App.api('/api/people', {
        method: 'POST',
        body: Object.assign({}, result.value, { is_supplier: true, is_customer: false }),
      });
      App.toast('Proveedor creado exitosamente.');
      await loadSuppliers();
      populateCreditorSelects(created.id);
    } catch (error) {
      await App.showError(error);
    } finally {
      App.closeLoading();
    }
  }

  // -----------------------------------------------------------------------
  // Listado de Deudas
  // -----------------------------------------------------------------------
  function renderDebts() {
    const container = el('debts-list');
    if (!container) return;

    setText('debts-count', local.debts.length + (local.debts.length === 1 ? ' deuda' : ' deudas'));

    const pill = el('debt-filter-active-pill');
    if (pill) {
      if (local.filterSupplierName) {
        pill.hidden = false;
        setText('debt-filter-active-text', 'Filtrando por: ' + local.filterSupplierName);
      } else {
        pill.hidden = true;
      }
    }

    if (!local.debts.length) {
      container.innerHTML =
        '<div class="empty-state">' +
          '<strong>Sin deudas para mostrar</strong>' +
          '<p>' + (local.filterSupplierName ? 'Este proveedor no tiene deudas con el estado seleccionado.' : 'Ajusta los filtros o registra la primera deuda de un objeto del inventario.') + '</p>' +
        '</div>';
      return;
    }

    container.innerHTML = local.debts.map(function (debt) {
      const total = Number(debt.total_amount || 0);
      const paid = Number(debt.paid_amount || 0);
      const balance = Number(debt.balance || 0);
      const pct = total > 0 ? Math.max(0, Math.min(100, Math.round((paid / total) * 100))) : 0;
      const due = debt.due_date ? App.formatDateTime(debt.due_date, true) : 'Sin fecha';
      const personDoc = debt.creditor && debt.creditor.document_number
        ? ' · ' + debt.creditor.document_type + ' ' + debt.creditor.document_number
        : '';
      const paymentLabel = debt.payment_count === 1 ? '1 abono' : (debt.payment_count || 0) + ' abonos';

      return (
        '<article class="debt-card" data-id="' + debt.id + '">' +
          '<div class="debt-card-head">' +
            '<div class="debt-object">' +
              '<span class="debt-object-mark" aria-hidden="true">' +
                '<svg viewBox="0 0 24 24"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6"/><path d="M9 12h6"/><path d="M9 16h3"/></svg>' +
              '</span>' +
              '<div>' +
                '<strong class="debt-title">' + App.escapeHtml(debtTitle(debt)) + '</strong>' +
                '<span class="debt-meta mono">' + App.escapeHtml(debtMeta(debt)) + '</span>' +
              '</div>' +
            '</div>' +
            '<span class="badge ' + statusClass(debt) + '">' + statusLabel(debt) + '</span>' +
          '</div>' +
          '<div class="debt-amounts">' +
            '<div><span>Total</span><strong>' + money(total) + '</strong></div>' +
            '<div><span>Abonado</span><strong>' + money(paid) + '</strong></div>' +
            '<div><span>Saldo que debo</span><strong class="debt-balance">' + money(balance) + '</strong></div>' +
          '</div>' +
          '<div class="debt-progress" role="progressbar" aria-label="Progreso de pago" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + pct + '">' +
            '<span style="width:' + pct + '%"></span>' +
          '</div>' +
          '<div class="debt-card-foot">' +
            '<div class="debt-creditor">' +
              '<span>Proveedor / Acreedor</span>' +
              '<strong>' + App.escapeHtml(debt.creditor_name || '—') + personDoc + '</strong>' +
            '</div>' +
            '<div class="debt-due">' +
              '<span>Vence</span>' +
              '<strong>' + App.escapeHtml(due) + '</strong>' +
            '</div>' +
            '<div class="debt-payments-count">' + paymentLabel + '</div>' +
            '<div class="debt-actions">' +
              '<button class="btn btn-ghost btn-sm" type="button" data-action="detail" data-id="' + debt.id + '">Detalle</button>' +
              (balance > 0
                ? '<button class="btn btn-primary btn-sm" type="button" data-action="pay" data-id="' + debt.id + '">Abonar</button>'
                : '<button class="btn btn-ghost btn-sm" type="button" disabled>Pagada</button>') +
            '</div>' +
          '</div>' +
        '</article>'
      );
    }).join('');
  }

  async function loadSummary() {
    local.summary = await App.api(withStore('/api/debts/summary'));
    renderSummary();
  }

  async function loadSuppliersSummary() {
    local.suppliersSummary = await App.api(withStore('/api/debts/by-supplier'));
    renderSupplierBreakdown();
  }

  async function loadSuppliers() {
    try {
      const results = await Promise.all([
        App.api(withStore('/api/debts/by-supplier?all=1')),
        App.api('/api/people?is_supplier=1&limit=500'),
      ]);
      const bySup = results[0] || [];
      const people = results[1] || [];
      const map = new Map();

      people.forEach(function (p) {
        map.set(Number(p.id), {
          creditor_person_id: p.id,
          id: p.id,
          creditor_name: p.full_name,
          full_name: p.full_name,
          document_type: p.document_type || 'NIT',
          document_number: p.document_number,
          phone: p.phone,
          email: p.email,
          address: p.address,
          notes: p.notes,
          balance: 0,
          total_amount: 0,
          paid_amount: 0,
          active_count: 0,
          debt_count: 0,
        });
      });

      bySup.forEach(function (s) {
        const id = Number(s.creditor_person_id || s.id);
        if (id && map.has(id)) {
          Object.assign(map.get(id), s);
        } else if (id) {
          map.set(id, s);
        } else if (s.creditor_name) {
          const key = 'legacy:' + s.creditor_name.toLowerCase();
          if (!map.has(key)) {
            map.set(key, {
              creditor_person_id: null,
              id: null,
              is_legacy: true,
              legacy_key: 'legacy:' + s.creditor_name,
              creditor_name: s.creditor_name,
              full_name: s.creditor_name,
              balance: s.balance || 0,
              active_count: s.active_count || 0,
              debt_count: s.debt_count || 0,
            });
          }
        }
      });

      local.people = Array.from(map.values()).sort(function (a, b) {
        if (Boolean(a.is_legacy) !== Boolean(b.is_legacy)) {
          return a.is_legacy ? 1 : -1;
        }
        if ((b.balance || 0) !== (a.balance || 0)) return (b.balance || 0) - (a.balance || 0);
        return (a.creditor_name || '').localeCompare(b.creditor_name || '');
      });
      populateCreditorSelects();
      renderSuppliersList();
    } catch (e) {
      console.error(e);
    }
  }

  function populateCreditorSelects(selectedPersonId) {
    const creditorSelect = el('debt-creditor-person');
    if (creditorSelect) {
      const currentVal = selectedPersonId !== undefined ? String(selectedPersonId) : creditorSelect.value;
      const savedPeople = (local.people || []).filter(function (p) { return !p.is_legacy && (p.creditor_person_id || p.id); });
      const legacyCreditors = (local.people || []).filter(function (p) { return p.is_legacy; });

      const options = ['<option value="">Selecciona un proveedor guardado…</option>'];

      if (savedPeople.length) {
        options.push('<optgroup label="Proveedores guardados">');
        savedPeople.forEach(function (p) {
          const id = p.creditor_person_id || p.id;
          const name = p.creditor_name || p.full_name;
          const doc = p.document_number ? ' · ' + (p.document_type || 'NIT') + ' ' + p.document_number : '';
          options.push('<option value="' + id + '">' + App.escapeHtml(name + doc) + '</option>');
        });
        options.push('</optgroup>');
      }

      if (legacyCreditors.length) {
        options.push('<optgroup label="Acreedores de deudas anteriores">');
        legacyCreditors.forEach(function (p) {
          options.push('<option value="' + App.escapeHtml(p.legacy_key) + '">' + App.escapeHtml(p.creditor_name) + ' (Historial)</option>');
        });
        options.push('</optgroup>');
      }

      creditorSelect.innerHTML = options.join('');
      if (currentVal) creditorSelect.value = currentVal;
    }

    const filterSupplierSelect = el('debt-filter-supplier');
    if (filterSupplierSelect) {
      const currentFilter = local.filterSupplierId ? String(local.filterSupplierId) : (local.filterSupplierName ? ('name:' + local.filterSupplierName) : '');
      const savedPeople = (local.people || []).filter(function (p) { return !p.is_legacy && (p.creditor_person_id || p.id); });
      const legacyCreditors = (local.people || []).filter(function (p) { return p.is_legacy; });

      const options = ['<option value="">Todos los proveedores</option>'];

      if (savedPeople.length) {
        options.push('<optgroup label="Proveedores guardados">');
        savedPeople.forEach(function (p) {
          const id = p.creditor_person_id || p.id;
          const name = p.creditor_name || p.full_name;
          options.push('<option value="' + id + '">' + App.escapeHtml(name) + '</option>');
        });
        options.push('</optgroup>');
      }

      if (legacyCreditors.length) {
        options.push('<optgroup label="Acreedores de deudas anteriores">');
        legacyCreditors.forEach(function (p) {
          options.push('<option value="name:' + App.escapeHtml(p.creditor_name) + '">' + App.escapeHtml(p.creditor_name) + '</option>');
        });
        options.push('</optgroup>');
      }

      filterSupplierSelect.innerHTML = options.join('');
      if (currentFilter) filterSupplierSelect.value = currentFilter;
    }

    const pendingFilterSelect = el('pending-filter-supplier');
    if (pendingFilterSelect) {
      const currentVal = pendingFilterSelect.value || '';
      const savedPeople = (local.people || []).filter(function (p) { return !p.is_legacy && (p.creditor_person_id || p.id); });
      const legacyCreditors = (local.people || []).filter(function (p) { return p.is_legacy; });

      const options = ['<option value="">Todos los proveedores</option>'];

      if (savedPeople.length) {
        options.push('<optgroup label="Proveedores guardados">');
        savedPeople.forEach(function (p) {
          const id = p.creditor_person_id || p.id;
          const name = p.creditor_name || p.full_name;
          options.push('<option value="' + id + '">' + App.escapeHtml(name) + '</option>');
        });
        options.push('</optgroup>');
      }

      if (legacyCreditors.length) {
        options.push('<optgroup label="Acreedores de deudas anteriores">');
        legacyCreditors.forEach(function (p) {
          options.push('<option value="name:' + App.escapeHtml(p.creditor_name) + '">' + App.escapeHtml(p.creditor_name) + '</option>');
        });
        options.push('</optgroup>');
      }

      pendingFilterSelect.innerHTML = options.join('');
      if (currentVal) pendingFilterSelect.value = currentVal;
    }
  }

  async function loadDebts() {
    const params = [];
    const storeId = App.currentStoreId();
    if (storeId) params.push('store_id=' + encodeURIComponent(storeId));
    const search = el('debt-search').value.trim();
    if (search) params.push('search=' + encodeURIComponent(search));
    const status = el('debt-status').value;
    if (status) params.push('status=' + encodeURIComponent(status));
    if (local.filterSupplierId) {
      params.push('creditor_person_id=' + encodeURIComponent(local.filterSupplierId));
    } else if (local.filterSupplierName) {
      params.push('creditor_name=' + encodeURIComponent(local.filterSupplierName));
    }
    params.push('limit=500');

    local.debts = await App.api('/api/debts?' + params.join('&'));
    renderDebts();
  }

  async function loadAll() {
    await Promise.all([
      loadSummary(),
      loadSuppliersSummary(),
      loadSuppliers(),
      loadDebts(),
      loadPending(),
      loadClosing(),
    ]);
  }

  function renderPending() {
    const container = el('pending-list');
    if (!container) return;

    const searchVal = (el('pending-search') ? el('pending-search').value : '').trim().toLowerCase();
    const supplierVal = el('pending-filter-supplier') ? el('pending-filter-supplier').value : '';

    let filtered = local.pending || [];
    if (supplierVal) {
      if (supplierVal.startsWith('name:')) {
        const targetName = supplierVal.substring(5).toLowerCase();
        filtered = filtered.filter(function (d) {
          return (d.supplier_name || '').toLowerCase() === targetName;
        });
      } else {
        const targetId = Number(supplierVal);
        filtered = filtered.filter(function (d) {
          return Number(d.supplier_id) === targetId;
        });
      }
    }

    if (searchVal) {
      filtered = filtered.filter(function (d) {
        const hay = [
          d.imei,
          d.title,
          d.brand,
          d.model,
          d.store_name,
          d.supplier_name,
        ].filter(Boolean).join(' ').toLowerCase();
        return hay.includes(searchVal);
      });
    }

    const countLabel = filtered.length + (filtered.length === 1 ? ' equipo' : ' equipos') +
      (filtered.length !== local.pending.length ? ' (filtrados de ' + local.pending.length + ')' : '');
    setText('pending-count', countLabel);

    if (!filtered.length) {
      container.innerHTML =
        '<div class="empty-state">' +
          '<strong>Sin deudas pendientes</strong>' +
          '<p>' + (local.pending.length ? 'Ningún equipo coincide con los filtros aplicados.' : 'Los equipos que ingresen al inventario con "deuda pendiente" aparecerán aquí.') + '</p>' +
        '</div>';
      return;
    }

    container.innerHTML = filtered.map(function (device) {
      const meta = (device.serial_label || 'IMEI') + ' ' + device.imei +
        (device.store_name ? ' · ' + device.store_name : '');
      const supplierTag = device.supplier_name
        ? '<span class="badge" style="background:rgba(59,130,246,0.15);color:#60a5fa;border:1px solid rgba(59,130,246,0.3);font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;">' +
            App.escapeHtml(device.supplier_name) +
          '</span>'
        : '<span class="badge" style="background:rgba(255,255,255,0.06);color:var(--text-muted,#888);font-size:11px;">Sin proveedor</span>';

      return (
        '<article class="debt-card" data-device-id="' + device.id + '">' +
          '<div class="debt-card-head">' +
            '<div class="debt-object">' +
              '<span class="debt-object-mark" aria-hidden="true">' +
                '<svg viewBox="0 0 24 24"><rect x="7" y="2.6" width="10" height="18.8" rx="2.4"/><path d="M10.6 18.4h2.8"/></svg>' +
              '</span>' +
              '<div>' +
                '<strong class="debt-title">' + App.escapeHtml(device.title) + '</strong>' +
                '<span class="debt-meta mono">' + App.escapeHtml(meta) + '</span>' +
              '</div>' +
            '</div>' +
            '<div style="display:flex;gap:6px;align-items:center;">' +
              supplierTag +
              '<span class="badge debt-badge-vencida">Sin definir</span>' +
            '</div>' +
          '</div>' +
          '<div class="debt-card-foot">' +
            '<div class="debt-creditor">' +
              '<span>Proveedor asignado</span>' +
              '<strong>' + App.escapeHtml(device.supplier_name || 'Por definir') + '</strong>' +
              '<br><span class="cell-muted">Ingresado ' + App.escapeHtml(App.formatDateTime(device.created_at)) + '</span>' +
            '</div>' +
            '<div class="debt-due">' +
              '<span>Costo de compra</span>' +
              '<strong>' + (device.purchase_price > 1 ? money(device.purchase_price) : 'Por definir') + '</strong>' +
            '</div>' +
            '<div class="debt-actions">' +
              '<button class="btn btn-primary btn-sm" type="button" data-action="define" data-id="' + device.id + '">Definir deuda</button>' +
            '</div>' +
          '</div>' +
        '</article>'
      );
    }).join('');
  }

  async function loadPending() {
    local.pending = await App.api(withStore('/api/debts/pending-devices'));
    renderPending();
  }

  async function definePendingDebt(device) {
    const rawOptions = (local.people || []).map(function (p) {
      const id = p.creditor_person_id || p.id;
      const name = p.creditor_name || p.full_name;
      return '<option value="' + id + '" data-name="' + App.escapeHtml(name) + '">' + App.escapeHtml(name) + '</option>';
    });

    if (device.supplier_id && !(local.people || []).some(function (p) { return Number(p.creditor_person_id || p.id) === Number(device.supplier_id); })) {
      rawOptions.unshift(
        '<option value="' + device.supplier_id + '" data-name="' + App.escapeHtml(device.supplier_name || 'Proveedor') + '">' +
          App.escapeHtml(device.supplier_name || 'Proveedor') +
        '</option>'
      );
    }

    const supplierOptions = ['<option value="">-- Selecciona un proveedor guardado --</option>'].concat(rawOptions).join('');

    const result = await App.fire({
      title: 'Definir deuda pendiente',
      html:
        '<p class="small muted">' + App.escapeHtml(device.title) + ' · ' +
          App.escapeHtml((device.serial_label || 'IMEI') + ' ' + device.imei) + '</p>' +
        '<div class="form-group">' +
          '<label for="pd-purchase">Costo de compra del equipo</label>' +
          '<input type="number" id="pd-purchase" min="1" step="1" inputmode="numeric" value="' +
            (device.purchase_price > 1 ? Math.round(device.purchase_price) : '') + '">' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="pd-amount">Monto de la deuda</label>' +
          '<input type="number" id="pd-amount" min="1" step="1" inputmode="numeric" placeholder="0">' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="pd-supplier-select">Proveedor guardado</label>' +
          '<select id="pd-supplier-select">' + supplierOptions + '</select>' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="pd-creditor">Nombre del acreedor / Proveedor</label>' +
          '<input type="text" id="pd-creditor" maxlength="150" placeholder="Nombre del proveedor">' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="pd-due">Fecha límite (opcional)</label>' +
          '<input type="date" id="pd-due">' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="pd-notes">Notas</label>' +
          '<input type="text" id="pd-notes" maxlength="2000" placeholder="Opcional">' +
        '</div>' +
        '<p class="form-hint">La deuda no puede superar el costo del equipo.</p>',
      showCancelButton: true,
      confirmButtonText: 'Guardar deuda',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const select = document.getElementById('pd-supplier-select');
        const inputCreditor = document.getElementById('pd-creditor');

        if (device.supplier_id && select) {
          select.value = String(device.supplier_id);
        }
        if (device.supplier_name && inputCreditor) {
          inputCreditor.value = device.supplier_name;
        } else if (select && select.value && inputCreditor) {
          const opt = select.options[select.selectedIndex];
          if (opt && opt.getAttribute('data-name')) {
            inputCreditor.value = opt.getAttribute('data-name');
          }
        }

        if (select && inputCreditor) {
          select.addEventListener('change', function () {
            const opt = select.options[select.selectedIndex];
            if (opt && opt.getAttribute('data-name')) {
              inputCreditor.value = opt.getAttribute('data-name');
            }
          });
        }
      },
      preConfirm: function () {
        const purchase = Math.round(Number(document.getElementById('pd-purchase').value || 0));
        const amount = Math.round(Number(document.getElementById('pd-amount').value || 0));
        const creditor = (document.getElementById('pd-creditor').value || '').trim();
        const personId = Number(document.getElementById('pd-supplier-select').value || 0);

        if (!Number.isFinite(purchase) || purchase <= 0) {
          window.Swal.showValidationMessage('Escribe el costo de compra del equipo.');
          return false;
        }
        if (!Number.isFinite(amount) || amount <= 0) {
          window.Swal.showValidationMessage('Escribe el monto de la deuda.');
          return false;
        }
        if (amount > purchase) {
          window.Swal.showValidationMessage('La deuda no puede superar el costo del equipo.');
          return false;
        }
        if (!creditor && !personId) {
          window.Swal.showValidationMessage('Selecciona o escribe el proveedor.');
          return false;
        }
        return {
          purchase_price: purchase,
          debt_amount: amount,
          creditor_person_id: personId || null,
          creditor_name: creditor || 'Proveedor',
          due_date: document.getElementById('pd-due').value || null,
          notes: document.getElementById('pd-notes').value.trim() || null,
        };
      },
    });

    if (!result || !result.isConfirmed) return;

    App.loading('Guardando deuda…');
    try {
      await App.api('/api/debts/pending-devices/' + device.id + '/define', {
        method: 'POST',
        body: result.value,
      });
      App.closeLoading();
      App.toast('Deuda registrada.');
      await loadAll();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Cierre de Equipos con Deuda (Pestaña Cuadre Pendientes)
  // -----------------------------------------------------------------------
  const CLOSING_STATE_CSS = { pagada: 'badge-active', pendiente: 'badge-warning', sin_deuda: 'badge-inactive' };
  const CLOSING_STATUS_LABEL = { cuadrada: 'Cuadrado', abierta: 'Abierto' };

  const closing = { data: null, history: [] };

  function closingDay() {
    const input = el('closing-date');
    return input && input.value ? input.value : '';
  }

  function closingFrom() {
    const input = el('closing-from');
    return input && input.value ? input.value : '';
  }

  function setClosingDateToToday() {
    const input = el('closing-date');
    if (!input || input.value) return;
    const now = new Date();
    const pad = function (n) { return String(n).padStart(2, '0'); };
    input.value = now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate());
  }

  function closingParams() {
    const params = [];
    const store = App.currentStoreId();
    if (store) params.push('store_id=' + store);
    const day = closingDay();
    if (day) params.push('business_date=' + day);
    const from = closingFrom();
    if (from) params.push('from_date=' + from);
    return params;
  }

  function closingQuery(path) {
    const params = closingParams();
    return params.length ? path + '?' + params.join('&') : path;
  }

  function renderClosingItems(items) {
    const body = el('closing-tbody');
    if (!body) return;
    if (!items.length) {
      body.innerHTML = '<tr><td colspan="7" class="empty-state">' +
        '<strong>Sin equipos con deuda por cuadrar</strong>' +
        '<p>Las ventas con deuda sin definir o sin pagar aparecen aquí, se arrastren del día que sean.</p></td></tr>';
      return;
    }
    body.innerHTML = items.map(function (item) {
      const device = item.device || {};
      const debt = item.debt;
      const days = Number(item.days_open || 0);
      return '<tr>' +
        '<td><strong>' + App.escapeHtml(device.title || item.description || 'Equipo') + '</strong>' +
          '<br><span class="cell-muted mono">' +
            App.escapeHtml((device.serial_label || 'IMEI') + ' ' + (device.imei || '—')) +
          '</span></td>' +
        '<td class="cell-nowrap">' + App.escapeHtml(item.sold_date || '—') +
          '<br><span class="cell-muted">' + (days === 0
            ? 'hoy'
            : 'hace ' + days + (days === 1 ? ' día' : ' días')) + '</span></td>' +
        '<td>' + App.escapeHtml((item.customer && item.customer.name) || '—') +
          (item.customer && item.customer.phone
            ? '<br><span class="cell-muted">' + App.escapeHtml(item.customer.phone) + '</span>'
            : '') + '</td>' +
        '<td class="cell-nowrap">' + App.escapeHtml(item.talonario_number || item.receipt_number || '—') + '</td>' +
        '<td class="text-right">' + App.formatMoney(item.pending_value) + '</td>' +
        '<td>' + (debt
          ? App.escapeHtml(debt.creditor_name || '—') +
            '<br><span class="cell-muted">' + App.formatMoney(debt.balance) + ' por pagar</span>'
          : '<span class="muted">Sin definir</span>') + '</td>' +
        '<td><span class="badge ' + (CLOSING_STATE_CSS[item.state] || '') + '">' +
          App.escapeHtml(item.state_label) + '</span>' +
          (item.state === 'sin_deuda' && device.id
            ? '<br><button class="btn btn-ghost btn-sm mt-1" type="button" data-closing-action="define" data-id="' +
              device.id + '">Definir deuda</button>'
            : '') + '</td>' +
        '</tr>';
    }).join('');
  }

  function renderClosing(summary) {
    closing.data = summary;
    const calc = summary.calculated || {};
    const counts = summary.counts || {};
    const items = summary.items || [];
    setText('closing-total', App.formatMoney(calc.total_amount));
    setText('closing-paid', App.formatMoney(calc.paid_amount));
    setText('closing-pending', App.formatMoney(calc.pending_amount));
    setText('closing-devices-hint', items.length + (items.length === 1 ? ' equipo' : ' equipos') +
      ' · acumulado al ' + (summary.business_date || '—') +
      (summary.first_sold_date && summary.first_sold_date !== summary.business_date
        ? ' · arrastra desde ' + summary.first_sold_date
        : ''));
    setText('closing-paid-hint', 'Abonos registrados hasta ' + (summary.business_date || 'la fecha'));
    setText('closing-without-hint',
      (counts.sin_deuda || 0) + ' por definir · ' + (counts.pendiente || 0) + ' por pagar · ' +
      (counts.pagada || 0) + ' pagadas · se debe ' +
      App.formatMoney(calc.supplier_balance) + ' al proveedor');
    const saved = summary.closing;
    setText('closing-state', saved ? (CLOSING_STATUS_LABEL[saved.status] || saved.status) : 'Sin cerrar');
    setText('closing-by-hint', saved
      ? (saved.closed_by || '—') + ' · ' + App.formatDateTime(saved.closed_at)
      : 'Guarda el cuadre acumulado de esta fecha');
    if (saved) {
      el('closing-status').value = saved.status;
      el('closing-notes').value = saved.notes || '';
    }
    renderClosingItems(items);
  }

  function renderClosingHistory() {
    const wrap = el('closing-history-wrap');
    const body = el('closing-history');
    if (!wrap || !body) return;
    if (!closing.history.length) {
      wrap.hidden = true;
      body.innerHTML = '';
      return;
    }
    body.innerHTML = closing.history.map(function (row) {
      return '<tr>' +
        '<td class="cell-nowrap">' + App.escapeHtml(row.business_date) + '</td>' +
        '<td>' + App.escapeHtml(row.store_name || '—') + '</td>' +
        '<td class="text-right">' + App.formatMoney(row.total_amount) + '</td>' +
        '<td class="text-right">' + App.formatMoney(row.paid_amount) + '</td>' +
        '<td class="text-right text-danger">' + App.formatMoney(row.pending_amount) + '</td>' +
        '<td>' + App.escapeHtml(CLOSING_STATUS_LABEL[row.status] || row.status) + '</td>' +
        '<td>' + App.escapeHtml(row.closed_by || '—') +
          '<br><span class="cell-muted">' + App.escapeHtml(App.formatDateTime(row.closed_at)) + '</span></td>' +
        '</tr>';
    }).join('');
    wrap.hidden = false;
  }

  async function loadClosing() {
    if (!App.currentStoreId()) {
      closing.data = null;
      closing.history = [];
      ['closing-total', 'closing-paid', 'closing-pending'].forEach(function (id) {
        setText(id, '—');
      });
      setText('closing-devices-hint', 'Selecciona una tienda');
      setText('closing-without-hint', 'El cuadre se cierra por tienda');
      setText('closing-state', 'Sin cerrar');
      setText('closing-by-hint', 'Selecciona la tienda para ver el acumulado');
      const body = el('closing-tbody');
      if (body) {
        body.innerHTML = '<tr><td colspan="7" class="empty-state">' +
          '<strong>Selecciona una tienda</strong>' +
          '<p>El cuadre de los equipos con deuda se acumula y se cierra por tienda.</p></td></tr>';
      }
      const wrap = el('closing-history-wrap');
      if (wrap) wrap.hidden = true;
      return;
    }
    const params = closingParams();
    try {
      const [summary, history] = await Promise.all([
        App.api(closingQuery('/api/debts/closings/summary')),
        App.api('/api/debts/closings' + (params.length ? '?' + params.join('&') : '')),
      ]);
      closing.history = history;
      renderClosing(summary);
      renderClosingHistory();
    } catch (error) {
      if (error.status === 403) {
        const panel = el('closing-panel');
        if (panel) panel.hidden = true;
        return;
      }
      throw error;
    }
  }

  async function saveClosing() {
    if (!App.currentStoreId()) {
      warn('Selecciona una tienda', 'El cuadre de equipos con deuda se guarda por tienda.');
      return;
    }
    const confirmed = await App.confirm({
      title: '¿Guardar el cuadre?',
      text: 'Guarda el acumulado, lo abonado y el saldo pendiente de los equipos con deuda hasta la fecha elegida.',
      confirmText: 'Guardar cuadre',
    });
    if (!confirmed) return;
    try {
      await App.api('/api/debts/closings', {
        method: 'POST',
        body: {
          store_id: App.currentStoreId(),
          business_date: closingDay() || null,
          from_date: closingFrom() || null,
          status: el('closing-status').value,
          notes: (el('closing-notes').value || '').trim(),
        },
      });
      App.toast('Cuadre guardado.');
      await loadClosing();
    } catch (error) {
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Formulario de Registrar Deuda
  // -----------------------------------------------------------------------
  async function loadFormOptions() {
    if (local.formLoaded) return;
    const results = await Promise.all([
      App.api(withStore('/api/inventory/devices?limit=500')),
      App.api(withStore('/api/inventory/stock?include_zero=0')),
    ]);
    local.devices = results[0] || [];
    local.products = results[1] || [];

    const deviceSelect = el('debt-device');
    deviceSelect.innerHTML = ['<option value="">Selecciona un dispositivo</option>'].concat(
      local.devices.map(function (device) {
        const title = ((device.brand || '') + ' ' + (device.model || '')).trim() || 'Dispositivo';
        const store = device.store_name ? ' · ' + device.store_name : '';
        return '<option value="' + device.id + '">' +
          App.escapeHtml(title + ' · IMEI ' + device.imei + store) +
          '</option>';
      })
    ).join('');

    const productSelect = el('debt-product');
    productSelect.innerHTML = ['<option value="">Selecciona un producto</option>'].concat(
      local.products.map(function (row) {
        return '<option value="' + row.store_id + ':' + row.catalog_product_id + '">' +
          App.escapeHtml(
            row.product_name + ' · ' + row.store_name + ' · ' + row.quantity + ' disponibles'
          ) +
          '</option>';
      })
    ).join('');

    populateCreditorSelects();
    local.formLoaded = true;
  }

  function setTarget(target) {
    local.target = target;
    document.querySelectorAll('#debt-target-tabs .tab').forEach(function (button) {
      const active = button.getAttribute('data-target') === target;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    document.querySelectorAll('[data-target-panel]').forEach(function (panel) {
      panel.hidden = panel.getAttribute('data-target-panel') !== target;
    });
  }

  function updatePreview() {
    const amount = Number(el('debt-amount').value || 0);
    setText('debt-preview', money(Number.isFinite(amount) ? amount : 0));
  }

  function resetForm() {
    setTarget('device');
    el('debt-device').value = '';
    el('debt-product').value = '';
    el('debt-description').value = '';
    el('debt-creditor-person').value = '';
    el('debt-creditor-name').value = '';
    el('debt-amount').value = '';
    el('debt-due-date').value = '';
    el('debt-notes').value = '';
    updatePreview();
  }

  async function openPanel(preselectedSupplierId) {
    switchTab('debts');
    el('debt-panel').hidden = false;
    resetForm();
    await loadSuppliers();
    try {
      await loadFormOptions();
    } catch (error) {
      await App.showError(error);
    }
    populateCreditorSelects(preselectedSupplierId);
    if (preselectedSupplierId) {
      el('debt-creditor-person').value = String(preselectedSupplierId);
      const person = (local.people || []).find(function (p) {
        return String(p.creditor_person_id || p.id) === String(preselectedSupplierId);
      });
      if (person) el('debt-creditor-name').value = person.creditor_name || person.full_name;
    }
    el('debt-panel').scrollIntoView({ behavior: 'smooth', block: 'start' });
    setTimeout(function () {
      const select = el('debt-device');
      if (select) select.focus();
    }, 120);
  }

  function closePanel() {
    el('debt-panel').hidden = true;
    resetForm();
  }

  function warn(title, text) {
    return App.fire({ icon: 'warning', title: title, text: text });
  }

  async function saveDebt() {
    if (local.saving) return;

    const amount = Math.round(Number(el('debt-amount').value || 0));
    if (!Number.isFinite(amount) || amount <= 0) {
      await warn('Monto inválido', 'Escribe el monto total de la deuda.');
      el('debt-amount').focus();
      return;
    }

    const payload = {
      total_amount: amount,
      due_date: el('debt-due-date').value || null,
      notes: el('debt-notes').value.trim() || null,
    };

    if (local.target === 'device') {
      const deviceId = Number(el('debt-device').value || 0);
      if (!deviceId) {
        await warn('Falta el dispositivo', 'Selecciona el equipo al que pertenece la deuda.');
        el('debt-device').focus();
        return;
      }
      payload.device_id = deviceId;
    } else if (local.target === 'product') {
      const raw = el('debt-product').value;
      if (!raw) {
        await warn('Falta el producto', 'Selecciona el producto al que pertenece la deuda.');
        el('debt-product').focus();
        return;
      }
      const parts = raw.split(':');
      payload.store_id = Number(parts[0]);
      payload.catalog_product_id = Number(parts[1]);
    } else {
      const description = el('debt-description').value.trim();
      if (!description) {
        await warn('Falta el objeto', 'Describe el objeto al que pertenece la deuda.');
        el('debt-description').focus();
        return;
      }
      const storeId = App.currentStoreId();
      if (!storeId) {
        await warn('Selecciona una tienda', 'Para un objeto libre debes elegir la tienda en la parte superior.');
        return;
      }
      payload.store_id = storeId;
      payload.description = description;
    }

    const rawVal = el('debt-creditor-person').value;
    let personId = 0;
    let creditorName = el('debt-creditor-name').value.trim();
    if (rawVal && rawVal.startsWith('legacy:')) {
      creditorName = rawVal.substring(7);
    } else if (rawVal) {
      personId = Number(rawVal);
    }
    if (!personId && !creditorName) {
      await warn('Falta el proveedor', 'Selecciona un proveedor guardado o crea uno nuevo.');
      el('debt-creditor-person').focus();
      return;
    }
    if (personId) payload.creditor_person_id = personId;
    if (creditorName) payload.creditor_name = creditorName;

    local.saving = true;
    el('btn-save-debt').disabled = true;
    App.loading('Guardando deuda…');
    try {
      await App.api('/api/debts', { method: 'POST', body: payload });
      App.closeLoading();
      App.toast('Deuda registrada.');
      closePanel();
      await loadAll();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    } finally {
      local.saving = false;
      el('btn-save-debt').disabled = false;
    }
  }

  function detailHtml(debt) {
    const payments = (debt.payments || []).map(function (payment) {
      return (
        '<tr>' +
          '<td>' + App.escapeHtml(App.formatDateTime(payment.created_at)) + '</td>' +
          '<td>' + App.escapeHtml(App.paymentLabel(payment.payment_method)) + '</td>' +
          '<td class="text-right mono">' + money(payment.amount) + '</td>' +
          '<td>' + App.escapeHtml(payment.user_name || '—') + '</td>' +
          '<td>' + App.escapeHtml(payment.notes || '—') + '</td>' +
        '</tr>'
      );
    }).join('');

    const due = debt.due_date ? App.formatDateTime(debt.due_date, true) : 'Sin fecha';
    const canDelete = (debt.payment_count || 0) === 0 && !debt.purchase_id;

    return (
      '<div class="debt-detail">' +
        '<div class="debt-detail-object">' +
          '<span class="eyebrow">' + App.escapeHtml(debtMeta(debt)) + '</span>' +
          '<strong>' + App.escapeHtml(debtTitle(debt)) + '</strong>' +
          '<p>' + App.escapeHtml(debt.description || '') + '</p>' +
          (debt.purchase_id
            ? '<p class="muted small">Origen: compra de usados #' + debt.purchase_id + '</p>'
            : '') +
        '</div>' +
        '<div class="debt-detail-grid">' +
          '<div><span>Total</span><strong>' + money(debt.total_amount) + '</strong></div>' +
          '<div><span>Abonado</span><strong>' + money(debt.paid_amount) + '</strong></div>' +
          '<div><span>Saldo que debo</span><strong class="debt-balance">' + money(debt.balance) + '</strong></div>' +
          '<div><span>Proveedor</span><strong>' + App.escapeHtml(debt.creditor_name || '—') + '</strong></div>' +
          '<div><span>Vence</span><strong>' + App.escapeHtml(due) + '</strong></div>' +
          '<div><span>Estado</span><strong>' + statusLabel(debt) + '</strong></div>' +
        '</div>' +
        (debt.notes
          ? '<div class="debt-detail-notes"><span>Notas</span><p>' + App.escapeHtml(debt.notes) + '</p></div>'
          : '') +
        '<div class="debt-detail-payments">' +
          '<div class="row-between"><h3>Historial de Abonos</h3><span class="muted small">' +
            (debt.payment_count || 0) + ' registrados</span></div>' +
          (payments
            ? '<div class="table-wrap"><table><thead><tr><th>Fecha</th><th>Método</th><th class="text-right">Monto</th><th>Registró</th><th>Notas</th></tr></thead><tbody>' + payments + '</tbody></table></div>'
            : '<p class="muted small">Todavía no hay abonos registrados.</p>') +
        '</div>' +
        (canDelete
          ? '<div class="debt-detail-danger"><button class="btn btn-danger btn-sm" type="button" id="debt-delete">Eliminar deuda</button></div>'
          : '') +
      '</div>'
    );
  }

  async function viewDebt(debt) {
    try {
      const detail = await App.api('/api/debts/' + debt.id);
      const canPay = Number(detail.balance) > 0;
      const result = await App.fire({
        title: 'Detalle de la deuda',
        html: detailHtml(detail),
        width: 760,
        showCancelButton: canPay,
        cancelButtonText: 'Cerrar',
        confirmButtonText: canPay ? 'Abonar' : 'Cerrar',
        reverseButtons: true,
        didOpen: function () {
          const deleteButton = document.getElementById('debt-delete');
          if (deleteButton) {
            deleteButton.addEventListener('click', function () {
              window.Swal.close();
              deleteDebt(detail);
            });
          }
        },
      });
      if (result && result.isConfirmed && canPay) {
        await payDebt(detail);
      }
    } catch (error) {
      await App.showError(error);
    }
  }

  async function payDebt(debt) {
    const balance = Number(debt.balance || 0);
    if (balance <= 0) {
      App.toast('Esta deuda ya está pagada.', 'info');
      return;
    }

    const result = await App.fire({
      title: 'Registrar abono a proveedor',
      html:
        '<div class="debt-pay-head">' +
          '<span class="eyebrow">Saldo pendiente</span>' +
          '<strong>' + money(balance) + '</strong>' +
          '<p>' + App.escapeHtml(debtTitle(debt)) + ' · Proveedor: ' + App.escapeHtml(debt.creditor_name || '') + '</p>' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="debt-pay-amount">Monto del abono</label>' +
          '<input type="number" id="debt-pay-amount" min="1" max="' + Math.round(balance) + '" step="1" inputmode="numeric" value="' + Math.round(balance) + '">' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="debt-pay-method">Método de pago</label>' +
          '<select id="debt-pay-method">' +
            '<option value="efectivo">Efectivo</option>' +
            '<option value="transferencia">Transferencia</option>' +
            '<option value="tarjeta">Tarjeta</option>' +
            '<option value="mixto">Mixto</option>' +
          '</select>' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="debt-pay-notes">Notas</label>' +
          '<input type="text" id="debt-pay-notes" maxlength="2000" placeholder="Opcional">' +
        '</div>' +
        '<p class="form-hint">Si el abono es en efectivo, se registrará como egreso en la caja del día.</p>',
      showCancelButton: true,
      confirmButtonText: 'Registrar abono',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const input = document.getElementById('debt-pay-amount');
        if (input) {
          input.focus();
          input.select();
        }
      },
      preConfirm: function () {
        const amount = Math.round(Number(document.getElementById('debt-pay-amount').value || 0));
        if (!Number.isFinite(amount) || amount <= 0) {
          window.Swal.showValidationMessage('Escribe un monto mayor que cero.');
          return false;
        }
        if (amount > balance) {
          window.Swal.showValidationMessage('El abono no puede superar el saldo pendiente.');
          return false;
        }
        return {
          amount: amount,
          payment_method: document.getElementById('debt-pay-method').value,
          notes: document.getElementById('debt-pay-notes').value.trim() || null,
        };
      },
    });

    if (!result || !result.isConfirmed) return;

    App.loading('Registrando abono…');
    try {
      await App.api('/api/debts/' + debt.id + '/payments', {
        method: 'POST',
        body: result.value,
      });
      App.closeLoading();
      App.toast('Abono registrado.');
      await loadAll();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  async function deleteDebt(debt) {
    const confirmed = await App.confirm({
      title: '¿Eliminar la deuda?',
      text: 'Solo se puede eliminar una deuda sin abonos. Esta acción no borra el objeto del inventario.',
      confirmText: 'Sí, eliminar',
      cancelText: 'Cancelar',
      icon: 'warning',
    });
    if (!confirmed) return;
    try {
      await App.api('/api/debts/' + debt.id, { method: 'DELETE' });
      App.toast('Deuda eliminada.');
      await loadAll();
    } catch (error) {
      await App.showError(error);
    }
  }

  function setSupplierFilter(supplierId, supplierName) {
    local.filterSupplierId = supplierId ? Number(supplierId) : null;
    local.filterSupplierName = supplierName || null;
    if (el('debt-filter-supplier')) {
      el('debt-filter-supplier').value = supplierId ? String(supplierId) : (supplierName ? ('name:' + supplierName) : '');
    }
    if (el('pending-filter-supplier')) {
      el('pending-filter-supplier').value = supplierId ? String(supplierId) : (supplierName ? ('name:' + supplierName) : '');
      renderPending();
    }
    switchTab('debts');
    loadDebts().catch(App.showError);
    const listNode = el('debts-list-card');
    if (listNode) listNode.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function clearSupplierFilter() {
    local.filterSupplierId = null;
    local.filterSupplierName = null;
    if (el('debt-filter-supplier')) {
      el('debt-filter-supplier').value = '';
    }
    if (el('pending-filter-supplier')) {
      el('pending-filter-supplier').value = '';
      renderPending();
    }
    loadDebts().catch(App.showError);
  }

  // -----------------------------------------------------------------------
  // Enlace de Eventos DOM
  // -----------------------------------------------------------------------
  function bindEvents() {
    // Cambio de pestañas principales
    document.querySelectorAll('[data-main-tab]').forEach(function (button) {
      button.addEventListener('click', function () {
        switchTab(button.getAttribute('data-main-tab'));
      });
    });

    // Botones de acción superior
    el('btn-debts-refresh').addEventListener('click', function () {
      loadAll().catch(App.showError);
    });
    el('btn-new-debt').addEventListener('click', function () {
      openPanel().catch(App.showError);
    });
    el('btn-cancel-debt').addEventListener('click', closePanel);
    el('btn-cancel-debt-top').addEventListener('click', closePanel);
    el('btn-save-debt').addEventListener('click', function () {
      saveDebt().catch(App.showError);
    });

    // Creación rápida de proveedor
    el('btn-quick-new-supplier').addEventListener('click', quickCreateSupplier);

    // Tipo de objeto en deuda
    el('debt-target-tabs').addEventListener('click', function (event) {
      const button = event.target.closest('[data-target]');
      if (!button) return;
      setTarget(button.getAttribute('data-target'));
    });

    // Sincronización del proveedor seleccionado
    el('debt-creditor-person').addEventListener('change', function () {
      const val = el('debt-creditor-person').value;
      if (val && val.startsWith('legacy:')) {
        el('debt-creditor-name').value = val.substring(7);
        return;
      }
      const person = (local.people || []).find(function (item) {
        return String(item.creditor_person_id || item.id) === val;
      });
      if (person) {
        el('debt-creditor-name').value = person.creditor_name || person.full_name;
      } else {
        el('debt-creditor-name').value = '';
      }
    });

    el('debt-amount').addEventListener('input', updatePreview);

    // Filtros de la lista de deudas
    el('debt-search').addEventListener('input', App.debounce(function () {
      loadDebts().catch(App.showError);
    }, 300));
    el('debt-status').addEventListener('change', function () {
      loadDebts().catch(App.showError);
    });
    el('debt-filter-supplier').addEventListener('change', function () {
      const val = el('debt-filter-supplier').value;
      if (val) {
        if (val.startsWith('name:')) {
          setSupplierFilter(null, val.substring(5));
        } else {
          const found = (local.people || []).find(function (p) {
            return String(p.creditor_person_id || p.id) === val;
          });
          setSupplierFilter(val, found ? (found.creditor_name || found.full_name) : null);
        }
      } else {
        clearSupplierFilter();
      }
    });
    el('btn-clear-supplier-filter').addEventListener('click', clearSupplierFilter);

    // Clicks en la tabla de desglose por proveedor
    el('supplier-breakdown-card').addEventListener('click', function (event) {
      const btn = event.target.closest('[data-breakdown-action]');
      if (!btn) return;
      const action = btn.getAttribute('data-breakdown-action');
      const supplierId = btn.getAttribute('data-id');
      const supplierName = btn.getAttribute('data-name');

      if (action === 'filter') {
        setSupplierFilter(supplierId, supplierName);
      } else if (action === 'add-debt') {
        openPanel(supplierId).catch(App.showError);
      }
    });

    // Clicks en la lista de deudas
    el('debts-list').addEventListener('click', function (event) {
      const button = event.target.closest('[data-action]');
      if (!button) return;
      const debt = local.debts.find(function (item) {
        return String(item.id) === button.getAttribute('data-id');
      });
      if (!debt) return;
      if (button.getAttribute('data-action') === 'pay') {
        payDebt(debt).catch(App.showError);
      } else if (button.getAttribute('data-action') === 'detail') {
        viewDebt(debt).catch(App.showError);
      }
    });

    // Filtros de deudas pendientes por definir
    if (el('pending-filter-supplier')) {
      el('pending-filter-supplier').addEventListener('change', renderPending);
    }
    if (el('pending-search')) {
      el('pending-search').addEventListener('input', App.debounce(renderPending, 250));
    }

    // Clicks en deudas pendientes por definir
    el('pending-list').addEventListener('click', function (event) {
      const button = event.target.closest('[data-action="define"]');
      if (!button) return;
      const device = local.pending.find(function (item) {
        return String(item.id) === button.getAttribute('data-id');
      });
      if (device) definePendingDebt(device).catch(App.showError);
    });

    // Pestaña de Proveedores: formulario y búsqueda
    // El CSP bloquea onsubmit en línea: Enter no debe recargar la página.
    const supplierForm = el('supplier-form');
    if (supplierForm) supplierForm.addEventListener('submit', function (event) { event.preventDefault(); });
    el('btn-open-supplier-form').addEventListener('click', function () {
      openSupplierForm(null);
    });
    el('btn-cancel-supplier').addEventListener('click', closeSupplierForm);
    el('btn-cancel-supplier-top').addEventListener('click', closeSupplierForm);
    el('btn-save-supplier').addEventListener('click', saveSupplier);

    el('supplier-search').addEventListener('input', App.debounce(function () {
      renderSuppliersList();
    }, 200));

    // Clicks en tarjetas de proveedores
    el('suppliers-list').addEventListener('click', function (event) {
      const btn = event.target.closest('[data-supplier-action]');
      if (!btn) return;
      const action = btn.getAttribute('data-supplier-action');
      const supplierId = btn.getAttribute('data-id');
      const supplierName = btn.getAttribute('data-name');

      if (action === 'view-debts') {
        setSupplierFilter(supplierId, supplierName);
      } else if (action === 'add-debt') {
        openPanel(supplierId).catch(App.showError);
      } else if (action === 'edit') {
        const found = (local.people || []).find(function (p) {
          return String(p.creditor_person_id || p.id) === String(supplierId);
        });
        if (found) openSupplierForm(found);
      } else if (action === 'delete') {
        deleteSupplier(supplierId);
      }
    });

    // Cierres de Equipos con Deuda
    setClosingDateToToday();
    el('closing-date').addEventListener('change', function () {
      loadClosing().catch(App.showError);
    });
    el('closing-from').addEventListener('change', function () {
      loadClosing().catch(App.showError);
    });
    el('btn-closing-refresh').addEventListener('click', function () {
      loadClosing().catch(App.showError);
    });
    el('btn-closing-save').addEventListener('click', function () {
      saveClosing().catch(App.showError);
    });
    el('closing-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('[data-closing-action="define"]');
      if (!button) return;
      const items = (closing.data && closing.data.items) || [];
      const match = items.find(function (item) {
        return item.device && String(item.device.id) === button.getAttribute('data-id');
      });
      if (match) definePendingDebt(match.device).catch(App.showError);
    });
  }

  // -----------------------------------------------------------------------
  // Inicialización de la Aplicación
  // -----------------------------------------------------------------------
  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('debts'))) return;

    bindEvents();

    // Comprobar parámetro en URL (ej. /deudas?tab=suppliers o ?filter_supplier= o ?new_debt_supplier=)
    const urlParams = new URLSearchParams(window.location.search);
    const initialTab = urlParams.get('tab');
    if (initialTab === 'suppliers' || initialTab === 'closings') {
      switchTab(initialTab);
    }
    const filterSup = urlParams.get('filter_supplier');
    if (filterSup) {
      local.filterSupplierId = Number(filterSup);
    }
    const newDebtSup = urlParams.get('new_debt_supplier');
    if (newDebtSup) {
      setTimeout(function () {
        openPanel(newDebtSup).catch(App.showError);
      }, 350);
    }

    try {
      await App.initStorePicker('page-store', function () {
        local.formLoaded = false;
        loadAll().catch(App.showError);
      });
      await loadAll();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
