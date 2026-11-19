/* Técnicos y tipos de reparación */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    technicians: [],
    repairTypes: [],
    loading: false,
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

  function statusBadge(active) {
    return active
      ? '<span class="badge badge-active">Activo</span>'
      : '<span class="badge badge-inactive">Inactivo</span>';
  }

  // -----------------------------------------------------------------------
  // Técnicos
  // -----------------------------------------------------------------------
  function technicianQuery() {
    const params = [];
    if (storeId()) params.push('store_id=' + encodeURIComponent(storeId()));
    const search = (el('technician-search').value || '').trim();
    if (search) params.push('search=' + encodeURIComponent(search));
    if (el('technician-active').value === 'all') params.push('include_inactive=true');
    return '/api/technicians' + (params.length ? '?' + params.join('&') : '');
  }

  function renderTechnicians() {
    const tbody = el('technicians-tbody');
    if (!tbody) return;
    const activeCount = local.technicians.filter(function (technician) { return technician.is_active; }).length;
    const activeOrders = local.technicians.reduce(function (sum, technician) {
      return sum + Number(technician.active_orders || 0);
    }, 0);
    setText('stat-tech-active', String(activeCount));
    setText('stat-tech-orders', String(activeOrders));
    setText('technicians-count', local.technicians.length + (local.technicians.length === 1 ? ' técnico' : ' técnicos'));

    if (!local.technicians.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-state"><strong>Sin técnicos</strong>Registra el primer técnico de la tienda.</td></tr>';
      return;
    }
    tbody.innerHTML = local.technicians.map(function (technician) {
      return [
        '<tr>',
        '<td><strong>' + App.escapeHtml(technician.name) + '</strong></td>',
        '<td>' + (technician.phone ? App.escapeHtml(technician.phone) : '<span class="muted">—</span>') + '</td>',
        '<td>' + App.escapeHtml(technician.store_name || '—') + '</td>',
        '<td class="text-right">' + Number(technician.active_orders || 0) + '</td>',
        '<td class="text-right">' + Number(technician.order_count || 0) + '</td>',
        '<td>' + statusBadge(technician.is_active) + '</td>',
        '<td><div class="table-actions">',
        '<button class="btn btn-ghost btn-sm" type="button" data-tech-action="edit" data-id="' + technician.id + '">Editar</button>',
        '<button class="btn btn-ghost btn-sm" type="button" data-tech-action="toggle" data-id="' + technician.id + '">' +
          (technician.is_active ? 'Desactivar' : 'Activar') + '</button>',
        '<button class="btn btn-danger btn-sm" type="button" data-tech-action="delete" data-id="' + technician.id + '">Eliminar</button>',
        '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function loadTechnicians() {
    local.technicians = await App.api(technicianQuery());
    renderTechnicians();
  }

  function technicianForm(technician) {
    const editing = !!technician;
    const value = function (field) {
      return editing && technician[field] != null ? App.escapeHtml(technician[field]) : '';
    };
    return [
      '<div class="form-grid">',
      '  <div class="form-group span-2">',
      '    <label for="tech-name">Nombre del técnico <span class="required">*</span></label>',
      '    <input type="text" id="tech-name" maxlength="150" value="' + value('name') + '" placeholder="Nombre y apellidos">',
      '  </div>',
      '  <div class="form-group span-2">',
      '    <label for="tech-phone">Teléfono</label>',
      '    <input type="tel" id="tech-phone" maxlength="30" value="' + value('phone') + '" placeholder="3001234567">',
      '  </div>',
      '  <div class="form-group span-2 checkbox-row">',
      '    <input type="checkbox" id="tech-active" ' + (!editing || technician.is_active ? 'checked' : '') + '>',
      '    <label for="tech-active">Técnico activo</label>',
      '  </div>',
      '</div>',
    ].join('');
  }

  async function openTechnicianModal(technician) {
    const editing = !!technician;
    if (!storeId()) {
      await App.fire({
        icon: 'warning',
        title: 'Selecciona una tienda',
        text: 'Elige la tienda de trabajo antes de crear un técnico.',
      });
      return;
    }
    const result = await App.fire({
      title: editing ? 'Editar técnico' : 'Nuevo técnico',
      html: technicianForm(technician),
      width: 600,
      showCancelButton: true,
      confirmButtonText: editing ? 'Guardar cambios' : 'Crear técnico',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const name = el('tech-name');
        if (name) name.focus();
      },
      preConfirm: function () {
        const name = (el('tech-name').value || '').trim();
        const phone = (el('tech-phone').value || '').trim();
        if (name.length < 2) {
          window.Swal.showValidationMessage('Escribe el nombre del técnico.');
          return false;
        }
        if (phone && !/^[0-9+\-\s()]{7,30}$/.test(phone)) {
          window.Swal.showValidationMessage('El teléfono no es válido.');
          return false;
        }
        return {
          store_id: storeId(),
          name: name,
          phone: phone,
          is_active: el('tech-active').checked,
        };
      },
    });

    if (!result.isConfirmed || !result.value) return;
    App.loading(editing ? 'Guardando técnico…' : 'Creando técnico…');
    try {
      if (editing) {
        await App.api('/api/technicians/' + technician.id, { method: 'PUT', body: result.value });
      } else {
        await App.api('/api/technicians', { method: 'POST', body: result.value });
      }
      App.closeLoading();
      App.toast(editing ? 'Técnico actualizado.' : 'Técnico creado.', 'success');
      await loadTechnicians();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  async function toggleTechnician(technician) {
    const confirmed = await App.confirm({
      title: (technician.is_active ? 'Desactivar' : 'Activar') + ' técnico',
      text: '¿Seguro que quieres ' + (technician.is_active ? 'desactivar' : 'activar') + ' a ' + technician.name + '?',
      confirmText: technician.is_active ? 'Sí, desactivar' : 'Sí, activar',
    });
    if (!confirmed) return;
    try {
      await App.api('/api/technicians/' + technician.id, {
        method: 'PUT',
        body: { is_active: !technician.is_active },
      });
      App.toast('Técnico ' + (technician.is_active ? 'desactivado' : 'activado') + '.', 'success');
      await loadTechnicians();
    } catch (error) {
      await App.showError(error);
    }
  }

  async function deleteTechnician(technician) {
    const confirmed = await App.confirm({
      title: 'Eliminar técnico',
      text: 'Se ocultará a ' + technician.name + '. Las órdenes históricas se conservan.',
      confirmText: 'Sí, eliminar',
    });
    if (!confirmed) return;
    try {
      await App.api('/api/technicians/' + technician.id, { method: 'DELETE' });
      App.toast('Técnico eliminado.', 'success');
      await loadTechnicians();
    } catch (error) {
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Tipos de reparación
  // -----------------------------------------------------------------------
  function repairQuery() {
    const params = [];
    const search = (el('repair-search').value || '').trim();
    if (search) params.push('search=' + encodeURIComponent(search));
    if (el('repair-active').value === 'all') params.push('include_inactive=true');
    return '/api/repair-types' + (params.length ? '?' + params.join('&') : '');
  }

  function renderRepairTypes() {
    const tbody = el('repair-types-tbody');
    if (!tbody) return;
    const active = local.repairTypes.filter(function (repair) { return repair.is_active; }).length;
    setText('stat-repair-types', String(active));
    setText('repair-types-count', local.repairTypes.length + (local.repairTypes.length === 1 ? ' tipo' : ' tipos'));
    if (!local.repairTypes.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty-state"><strong>Sin tipos</strong>Crea el primer tipo de reparación.</td></tr>';
      return;
    }
    tbody.innerHTML = local.repairTypes.map(function (repair) {
      return [
        '<tr>',
        '<td><strong>' + App.escapeHtml(repair.name) + '</strong></td>',
        '<td class="text-right">' + Number(repair.default_hours || 0) + ' h</td>',
        '<td>' + (repair.description ? App.escapeHtml(repair.description) : '<span class="muted">—</span>') + '</td>',
        '<td class="text-right">' + Number(repair.order_count || 0) + '</td>',
        '<td>' + statusBadge(repair.is_active) + '</td>',
        '<td><div class="table-actions">',
        '<button class="btn btn-ghost btn-sm" type="button" data-repair-action="edit" data-id="' + repair.id + '">Editar</button>',
        '<button class="btn btn-danger btn-sm" type="button" data-repair-action="delete" data-id="' + repair.id + '">Eliminar</button>',
        '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function loadRepairTypes() {
    local.repairTypes = await App.api(repairQuery());
    renderRepairTypes();
  }

  function repairForm(repair) {
    const editing = !!repair;
    const value = function (field) {
      return editing && repair[field] != null ? App.escapeHtml(repair[field]) : '';
    };
    return [
      '<div class="form-grid">',
      '  <div class="form-group span-2">',
      '    <label for="repair-name">Nombre <span class="required">*</span></label>',
      '    <input type="text" id="repair-name" maxlength="150" value="' + value('name') + '" placeholder="Ej.: Cambio de pantalla">',
      '  </div>',
      '  <div class="form-group">',
      '    <label for="repair-hours">Horas por defecto <span class="required">*</span></label>',
      '    <input type="number" id="repair-hours" min="0.01" max="999" step="0.5" value="' +
        (editing ? Number(repair.default_hours || 0) : 24) + '">',
      '  </div>',
      '  <div class="form-group checkbox-row">',
      '    <input type="checkbox" id="repair-type-active" ' + (!editing || repair.is_active ? 'checked' : '') + '>',
      '    <label for="repair-type-active">Activo</label>',
      '  </div>',
      '  <div class="form-group span-2">',
      '    <label for="repair-description">Descripción</label>',
      '    <textarea id="repair-description" maxlength="1000" placeholder="Detalle del trabajo">' + value('description') + '</textarea>',
      '  </div>',
      '</div>',
    ].join('');
  }

  async function openRepairModal(repair) {
    const editing = !!repair;
    const result = await App.fire({
      title: editing ? 'Editar tipo de reparación' : 'Nuevo tipo de reparación',
      html: repairForm(repair),
      width: 620,
      showCancelButton: true,
      confirmButtonText: editing ? 'Guardar cambios' : 'Crear tipo',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const name = el('repair-name');
        if (name) name.focus();
      },
      preConfirm: function () {
        const name = (el('repair-name').value || '').trim();
        const hours = Number(el('repair-hours').value || 0);
        if (name.length < 2) {
          window.Swal.showValidationMessage('Escribe el nombre del tipo de reparación.');
          return false;
        }
        if (!Number.isFinite(hours) || hours <= 0) {
          window.Swal.showValidationMessage('Las horas por defecto deben ser mayores que cero.');
          return false;
        }
        return {
          name: name,
          default_hours: hours,
          description: (el('repair-description').value || '').trim(),
          is_active: el('repair-type-active').checked,
        };
      },
    });

    if (!result.isConfirmed || !result.value) return;
    App.loading(editing ? 'Guardando tipo…' : 'Creando tipo…');
    try {
      if (editing) {
        await App.api('/api/repair-types/' + repair.id, { method: 'PUT', body: result.value });
      } else {
        await App.api('/api/repair-types', { method: 'POST', body: result.value });
      }
      App.closeLoading();
      App.toast(editing ? 'Tipo actualizado.' : 'Tipo creado.', 'success');
      await loadRepairTypes();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  async function deleteRepairType(repair) {
    const confirmed = await App.confirm({
      title: 'Eliminar tipo de reparación',
      text: 'Se ocultará "' + repair.name + '". Las órdenes históricas se conservan.',
      confirmText: 'Sí, eliminar',
    });
    if (!confirmed) return;
    try {
      await App.api('/api/repair-types/' + repair.id, { method: 'DELETE' });
      App.toast('Tipo eliminado.', 'success');
      await loadRepairTypes();
    } catch (error) {
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Tabs y arranque
  // -----------------------------------------------------------------------
  function bindTabs() {
    const tabs = document.querySelectorAll('#technician-tabs .tab');
    tabs.forEach(function (tab) {
      tab.addEventListener('click', function () {
        const target = tab.getAttribute('data-tab');
        tabs.forEach(function (item) {
          const active = item === tab;
          item.classList.toggle('is-active', active);
          item.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        el('panel-technicians').hidden = target !== 'technicians';
        el('panel-repairs').hidden = target !== 'repairs';
        if (target === 'repairs' && !local.repairTypes.length) {
          loadRepairTypes().catch(App.showError);
        }
      });
    });
  }

  function bindEvents() {
    el('btn-technicians-refresh').addEventListener('click', function () {
      loadTechnicians().catch(App.showError);
      if (!el('panel-repairs').hidden) loadRepairTypes().catch(App.showError);
    });
    el('btn-new-technician').addEventListener('click', function () { openTechnicianModal(null); });
    el('technician-search').addEventListener('input', App.debounce(function () {
      loadTechnicians().catch(App.showError);
    }, 350));
    el('technician-active').addEventListener('change', function () { loadTechnicians().catch(App.showError); });
    el('btn-technician-clear').addEventListener('click', function () {
      el('technician-search').value = '';
      el('technician-active').value = 'active';
      loadTechnicians().catch(App.showError);
    });
    el('technicians-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-tech-action]');
      if (!button) return;
      const id = Number(button.getAttribute('data-id'));
      const technician = local.technicians.find(function (item) { return item.id === id; });
      if (!technician) return;
      const action = button.getAttribute('data-tech-action');
      if (action === 'edit') openTechnicianModal(technician);
      else if (action === 'toggle') toggleTechnician(technician);
      else if (action === 'delete') deleteTechnician(technician);
    });

    el('btn-new-repair-type').addEventListener('click', function () { openRepairModal(null); });
    el('repair-search').addEventListener('input', App.debounce(function () {
      loadRepairTypes().catch(App.showError);
    }, 350));
    el('repair-active').addEventListener('change', function () { loadRepairTypes().catch(App.showError); });
    el('btn-repair-clear').addEventListener('click', function () {
      el('repair-search').value = '';
      el('repair-active').value = 'active';
      loadRepairTypes().catch(App.showError);
    });
    el('repair-types-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-repair-action]');
      if (!button) return;
      const id = Number(button.getAttribute('data-id'));
      const repair = local.repairTypes.find(function (item) { return item.id === id; });
      if (!repair) return;
      const action = button.getAttribute('data-repair-action');
      if (action === 'edit') openRepairModal(repair);
      else if (action === 'delete') deleteRepairType(repair);
    });
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('technicians'))) return;

    try {
      await App.initStorePicker('page-store', function () {
        loadTechnicians().catch(App.showError);
      }, { allowAll: false });
      bindTabs();
      bindEvents();
      await loadTechnicians();
      await loadRepairTypes();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
