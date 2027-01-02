/* Gestión de usuarios y roles */
(function (window, document) {
  'use strict';

  const local = {
    users: [],
    stores: [],
    isSuper: false,
    actor: null,
  };

  function isSelf(user) {
    return !!(local.actor && user && user.id === local.actor.id);
  }

  function fillStoreSelect(select, selectedId, includeInactive, allowAll) {
    if (!select) return;
    const options = [];
    if (allowAll) options.push('<option value="">Todas las tiendas</option>');
    else options.push('<option value="">Selecciona una tienda</option>');

    local.stores.forEach(function (store) {
      if (!includeInactive && !store.is_active) return;
      const selected = Number(selectedId) === store.id ? ' selected' : '';
      const suffix = store.is_active ? '' : ' (inactiva)';
      options.push(
        '<option value="' + store.id + '"' + selected + '>' +
        window.App.escapeHtml(store.name + ' · ' + store.code + suffix) +
        '</option>'
      );
    });
    select.innerHTML = options.join('');
  }

  function storesCell(user) {
    if (!user.store_name) return '<span class="muted">Todas</span>';
    const extras = (user.extra_stores || []).map(function (store) {
      return '<br><span class="muted small nowrap">+ ' + window.App.escapeHtml(store.name) + '</span>';
    });
    return window.App.escapeHtml(user.store_name) + extras.join('');
  }

  function renderTable() {
    const tbody = document.getElementById('users-tbody');
    const count = document.getElementById('users-count');
    if (!tbody) return;

    if (!local.users.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="empty-state"><strong>Sin usuarios</strong>No hay usuarios que coincidan con los filtros.</td></tr>';
      if (count) count.textContent = '0 usuarios';
      return;
    }

    tbody.innerHTML = local.users
      .map(function (user) {
        const active = user.is_active
          ? '<span class="badge badge-active">Activo</span>'
          : '<span class="badge badge-inactive">Inactivo</span>';
        const self = isSelf(user);
        const actions = [
          '<button type="button" class="btn btn-ghost btn-sm" data-action="edit-user" data-user-id="' + user.id + '">Editar</button>',
          '<button type="button" class="btn btn-ghost btn-sm" data-action="reset-user" data-user-id="' + user.id + '">Clave</button>',
        ];
        if (!self) {
          actions.push(
            '<button type="button" class="btn btn-ghost btn-sm" data-action="toggle-user" data-user-id="' + user.id + '">' +
            (user.is_active ? 'Desactivar' : 'Activar') + '</button>'
          );
          actions.push(
            '<button type="button" class="btn btn-danger btn-sm" data-action="delete-user" data-user-id="' + user.id + '">Eliminar</button>'
          );
        }
        return [
          '<tr>',
          '  <td><span class="cell-strong">' + window.App.escapeHtml(user.full_name) + '</span>' +
          (self ? ' <span class="badge">Tú</span>' : '') + '</td>',
          '  <td class="cell-mono">' + window.App.escapeHtml(user.email) + '</td>',
          '  <td><span class="badge badge-role badge-' + user.role + '">' + window.App.escapeHtml(window.App.roleLabel(user.role)) + '</span></td>',
          '  <td>' + storesCell(user) + '</td>',
          '  <td>' + (user.phone ? window.App.escapeHtml(user.phone) : '<span class="muted">—</span>') + '</td>',
          '  <td>' + active + '</td>',
          '  <td class="cell-muted">' + window.App.formatDateTime(user.last_login_at) + '</td>',
          '  <td><div class="table-actions">' + actions.join('') + '</div></td>',
          '</tr>',
        ].join('');
      })
      .join('');

    if (count) count.textContent = local.users.length + (local.users.length === 1 ? ' usuario' : ' usuarios');
  }

  function buildQuery() {
    const params = new URLSearchParams();
    if (local.isSuper) {
      const store = document.getElementById('filter-store').value;
      const role = document.getElementById('filter-role').value;
      if (store) params.set('store_id', store);
      if (role) params.set('role', role);
    }
    const search = document.getElementById('filter-search').value.trim();
    if (search) params.set('search', search);
    if (document.getElementById('filter-active').value === 'all') {
      params.set('include_inactive', 'true');
    }
    return params.toString();
  }

  async function loadUsers() {
    try {
      const query = buildQuery();
      local.users = await window.App.api('/api/users' + (query ? '?' + query : ''));
      renderTable();
    } catch (error) {
      await window.App.showError(error);
    }
  }

  async function loadStores() {
    if (!local.isSuper) return;
    try {
      local.stores = await window.App.api('/api/stores?include_inactive=true');
      fillStoreSelect(document.getElementById('filter-store'), '', false, true);
    } catch (error) {
      await window.App.showError(error);
    }
  }

  function userForm(user) {
    const editing = !!user;
    const superAdmin = local.isSuper;
    const self = editing && isSelf(user);
    const value = function (field) {
      return editing && user[field] != null ? window.App.escapeHtml(user[field]) : '';
    };

    const roleOptions = [
      { value: 'vendedor', label: 'Vendedor' },
      { value: 'administrador', label: 'Administrador' },
      { value: 'superadministrador', label: 'Superadministrador' },
    ];
    const roleSelect = roleOptions
      .map(function (role) {
        const selected = (editing ? user.role : 'vendedor') === role.value ? ' selected' : '';
        return '<option value="' + role.value + '"' + selected + '>' + role.label + '</option>';
      })
      .join('');

    const storeSelect = local.stores
      .filter(function (store) { return store.is_active || (editing && user.store_id === store.id); })
      .map(function (store) {
        const selected = editing && user.store_id === store.id ? ' selected' : '';
        return '<option value="' + store.id + '"' + selected + '>' +
          window.App.escapeHtml(store.name + ' · ' + store.code + (store.is_active ? '' : ' (inactiva)')) +
          '</option>';
      })
      .join('');

    const extraIds = (editing && user.extra_stores || []).map(function (store) { return store.id; });
    const extraChecks = local.stores
      .filter(function (store) { return store.is_active || extraIds.indexOf(store.id) !== -1; })
      .map(function (store) {
        return '<label class="checkbox-row" data-extra-store="' + store.id + '">' +
          '<input type="checkbox" value="' + store.id + '"' + (extraIds.indexOf(store.id) !== -1 ? ' checked' : '') + '>' +
          '<span>' + window.App.escapeHtml(store.name + (store.is_active ? '' : ' (inactiva)')) + '</span></label>';
      })
      .join('');

    return [
      '<div class="form-grid">',
      '  <div class="form-group span-2">',
      '    <label for="user-full-name">Nombre completo <span class="required">*</span></label>',
      '    <input type="text" id="user-full-name" maxlength="150" value="' + value('full_name') + '" placeholder="Nombre y apellidos">',
      '  </div>',
      '  <div class="form-group span-2">',
      '    <label for="user-email">Correo <span class="required">*</span></label>',
      '    <input type="email" id="user-email" maxlength="150" value="' + value('email') + '" placeholder="correo@dominio.com" autocomplete="off">',
      '  </div>',
      editing
        ? ''
        : [
            '  <div class="form-group span-2">',
            '    <label for="user-password">Contraseña inicial <span class="required">*</span></label>',
            '    <input type="password" id="user-password" autocomplete="new-password" placeholder="Mínimo 10 caracteres">',
            '    <span class="form-hint">Debe incluir letras y números. El usuario podrá cambiarla.</span>',
            '  </div>',
          ].join(''),
      '  <div class="form-group">',
      '    <label for="user-phone">Teléfono</label>',
      '    <input type="tel" id="user-phone" maxlength="30" value="' + value('phone') + '" placeholder="3001234567">',
      '  </div>',
      superAdmin
        ? [
            '  <div class="form-group" id="user-role-wrap">',
            '    <label for="user-role">Rol <span class="required">*</span></label>',
            '    <select id="user-role" ' + (self ? 'disabled' : '') + '>' + roleSelect + '</select>',
            self ? '    <span class="form-hint">No puedes cambiar tu propio rol.</span>' : '',
            '  </div>',
            '  <div class="form-group" id="user-store-wrap">',
            '    <label for="user-store">Tienda <span class="required">*</span></label>',
            '    <select id="user-store" ' + (self ? 'disabled' : '') + '>',
            '      <option value="">Selecciona una tienda</option>',
            storeSelect,
            '    </select>',
            '    <span class="form-hint">Los superadministradores no tienen tienda asignada.</span>',
            '  </div>',
            '  <div class="form-group span-2 extra-stores" id="user-extra-wrap" role="group" aria-labelledby="user-extra-label" hidden>',
            '    <span class="form-label" id="user-extra-label">También administra</span>',
            '    <div class="extra-stores-list">' + extraChecks + '</div>',
            '    <span class="form-hint">Podrá cambiar entre sus tiendas desde la barra de arriba.</span>',
            '  </div>',
          ].join('')
        : [
            '  <div class="form-group span-2">',
            '    <span class="form-label">Rol y tienda</span>',
            '    <div class="fieldset-note">Se creará como <strong>vendedor</strong> de <strong>' +
              window.App.escapeHtml(local.actor.store_name || 'tu tienda') + '</strong>.</div>',
            '  </div>',
          ].join(''),
      '  <div class="form-group span-2 checkbox-row">',
      '    <input type="checkbox" id="user-active" ' + (!editing || user.is_active ? 'checked' : '') + (self ? ' disabled' : '') + '>',
      '    <label for="user-active">Usuario activo</label>',
      '  </div>',
      '  <div class="form-group span-2 checkbox-row">',
      '    <input type="checkbox" id="user-personal" ' + (editing && user.can_personal_expenses ? 'checked' : '') + (self ? ' disabled' : '') + '>',
      '    <label for="user-personal">Puede registrar gastos y deudas del negocio (que pueden restar del plante)</label>',
      '  </div>',
      superAdmin
        ? [
            '  <div class="form-group span-2 checkbox-row" id="user-delete-wrap" hidden>',
            '    <input type="checkbox" id="user-delete-devices" ' + (editing && user.role === 'administrador' && user.can_delete_devices ? 'checked' : '') + '>',
            '    <label for="user-delete-devices">Puede borrar equipos del inventario (siempre con el motivo)</label>',
            '  </div>',
          ].join('')
        : '',
      '</div>',
    ].join('');
  }

  function syncRoleStore() {
    const role = document.getElementById('user-role');
    const store = document.getElementById('user-store');
    if (!role || !store) return;
    const isSuper = role.value === 'superadministrador';
    store.disabled = isSuper || role.disabled;
    if (isSuper) store.value = '';
    document.getElementById('user-delete-wrap').hidden = role.value !== 'administrador';

    // Solo un administrador puede tener varias tiendas, y la principal no se repite.
    const wrap = document.getElementById('user-extra-wrap');
    if (!wrap) return;
    let available = 0;
    wrap.querySelectorAll('[data-extra-store]').forEach(function (row) {
      const isMain = row.getAttribute('data-extra-store') === store.value;
      row.hidden = isMain;
      if (!isMain) available += 1;
    });
    wrap.hidden = role.value !== 'administrador' || !store.value || !available;
  }

  async function openUserModal(user) {
    const editing = !!user;
    if (local.isSuper && !local.stores.length) {
      await window.App.fire({
        icon: 'warning',
        title: 'Primero crea una tienda',
        text: 'Para crear un administrador o vendedor necesitas al menos una tienda activa.',
      });
      return;
    }

    const result = await window.App.formFire({
      title: editing ? 'Editar usuario' : 'Nuevo usuario',
      html: userForm(user),
      width: 660,
      showCancelButton: true,
      confirmButtonText: editing ? 'Guardar cambios' : 'Crear usuario',
      cancelButtonText: 'Cancelar',
      focusConfirm: false,
      didOpen: function () {
        const role = document.getElementById('user-role');
        if (role) {
          role.addEventListener('change', syncRoleStore);
          if (!role.disabled) role.value = editing ? user.role : 'vendedor';
          document.getElementById('user-store').addEventListener('change', syncRoleStore);
          syncRoleStore();
        }
        const name = document.getElementById('user-full-name');
        if (name) name.focus();
      },
      preConfirm: function () {
        const fullName = document.getElementById('user-full-name').value.trim();
        const email = document.getElementById('user-email').value.trim();
        const phone = document.getElementById('user-phone').value.trim();
        const active = document.getElementById('user-active').checked;
        const roleEl = document.getElementById('user-role');
        const storeEl = document.getElementById('user-store');
        const role = roleEl ? roleEl.value : 'vendedor';
        const storeId = storeEl ? storeEl.value : '';

        if (fullName.length < 3) {
          window.Swal.showValidationMessage('Escribe el nombre completo.');
          return false;
        }
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
          window.Swal.showValidationMessage('El correo no es válido.');
          return false;
        }
        if (phone && !/^[0-9+\-\s()]{7,30}$/.test(phone)) {
          window.Swal.showValidationMessage('El teléfono no es válido.');
          return false;
        }
        if (local.isSuper && role !== 'superadministrador' && !storeId) {
          window.Swal.showValidationMessage('Selecciona la tienda del usuario.');
          return false;
        }

        const payload = {
          full_name: fullName,
          email: email,
          phone: phone,
          is_active: active,
        };

        const personalEl = document.getElementById('user-personal');
        if (personalEl && !personalEl.disabled) {
          payload.can_personal_expenses = personalEl.checked;
        }

        if (local.isSuper && roleEl && !roleEl.disabled) {
          payload.role = role;
          payload.store_id = role === 'superadministrador' ? null : Number(storeId);
          if (role === 'administrador') {
            payload.can_delete_devices = document.getElementById('user-delete-devices').checked;
            payload.extra_store_ids = Array.from(
              document.querySelectorAll('#user-extra-wrap input:checked')
            ).map(function (input) { return Number(input.value); })
              .filter(function (id) { return id !== payload.store_id; });
          }
        }

        if (!editing) {
          const password = document.getElementById('user-password').value;
          if (password.length < 10) {
            window.Swal.showValidationMessage('La contraseña debe tener al menos 10 caracteres.');
            return false;
          }
          if (!/[A-Za-z]/.test(password) || !/[0-9]/.test(password)) {
            window.Swal.showValidationMessage('La contraseña debe incluir letras y números.');
            return false;
          }
          payload.password = password;
          if (!local.isSuper) {
            payload.role = 'vendedor';
          }
        }

        return payload;
      },
    }, function (value) {
      if (editing) {
        return window.App.api('/api/users/' + user.id, { method: 'PUT', body: value });
      } else {
        return window.App.api('/api/users', { method: 'POST', body: value });
      }
    });

    if (!result.isConfirmed || !result.value) return;

    try {
      window.App.toast(editing ? 'Usuario actualizado.' : 'Usuario creado.', 'success');
      await loadUsers();
    } catch (error) {
      window.App.closeLoading();
      await window.App.showError(error);
    }
  }

  async function resetPassword(user) {
    const result = await window.App.formFire({
      title: 'Restablecer contraseña',
      html: [
        '<p class="small muted">Usuario: <strong>' + window.App.escapeHtml(user.email) + '</strong></p>',
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label for="reset-new-password">Nueva contraseña</label>',
        '    <input type="password" id="reset-new-password" autocomplete="new-password">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="reset-confirm-password">Repetir contraseña</label>',
        '    <input type="password" id="reset-confirm-password" autocomplete="new-password">',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Restablecer',
      cancelButtonText: 'Cancelar',
      focusConfirm: false,
      preConfirm: function () {
        const next = document.getElementById('reset-new-password').value;
        const confirm = document.getElementById('reset-confirm-password').value;
        if (next.length < 10) {
          window.Swal.showValidationMessage('La contraseña debe tener al menos 10 caracteres.');
          return false;
        }
        if (!/[A-Za-z]/.test(next) || !/[0-9]/.test(next)) {
          window.Swal.showValidationMessage('Debe incluir letras y números.');
          return false;
        }
        if (next !== confirm) {
          window.Swal.showValidationMessage('Las contraseñas no coinciden.');
          return false;
        }
        return { new_password: next };
      },
    }, function (value) {
      return window.App.api('/api/users/' + user.id + '/reset-password', {
        method: 'POST',
        body: value,
      });
    });

    if (!result.isConfirmed || !result.value) return;
    try {
      window.App.toast('Contraseña restablecida.', 'success');
    } catch (error) {
      window.App.closeLoading();
      await window.App.showError(error);
    }
  }

  async function toggleUser(user) {
    const confirmed = await window.App.confirm({
      title: (user.is_active ? 'Desactivar' : 'Activar') + ' usuario',
      text: '¿Seguro que quieres ' + (user.is_active ? 'desactivar' : 'activar') + ' a ' + user.full_name + '?',
      confirmText: user.is_active ? 'Sí, desactivar' : 'Sí, activar',
      icon: 'warning',
    });
    if (!confirmed) return;

    try {
      await window.App.api('/api/users/' + user.id, {
        method: 'PUT',
        body: { is_active: !user.is_active },
      });
      window.App.toast('Usuario ' + (user.is_active ? 'desactivado' : 'activado') + '.', 'success');
      await loadUsers();
    } catch (error) {
      await window.App.showError(error);
    }
  }

  async function deleteUser(user) {
    const confirmed = await window.App.confirm({
      title: 'Eliminar usuario',
      text:
        'Se desactivará y ocultará a ' + user.full_name + ' (' + user.email + '). ' +
        'El historial de sus ventas y operaciones se conserva.',
      confirmText: 'Sí, eliminar',
      icon: 'warning',
    });
    if (!confirmed) return;

    try {
      await window.App.api('/api/users/' + user.id, { method: 'DELETE' });
      window.App.toast('Usuario eliminado.', 'success');
      await loadUsers();
    } catch (error) {
      await window.App.showError(error);
    }
  }

  function bindTable() {
    const tbody = document.getElementById('users-tbody');
    if (!tbody) return;
    tbody.addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const id = Number(button.getAttribute('data-user-id'));
      const user = local.users.find(function (item) { return item.id === id; });
      if (!user) return;

      const action = button.getAttribute('data-action');
      if (action === 'edit-user') openUserModal(user);
      if (action === 'reset-user') resetPassword(user);
      if (action === 'toggle-user') toggleUser(user);
      if (action === 'delete-user') deleteUser(user);
    });
  }

  function bindFilters() {
    const search = document.getElementById('filter-search');
    if (search) search.addEventListener('input', window.App.debounce(loadUsers, 350));

    ['filter-store', 'filter-role', 'filter-active'].forEach(function (id) {
      const el = document.getElementById(id);
      if (el) el.addEventListener('change', loadUsers);
    });

    const refresh = document.getElementById('btn-refresh-users');
    if (refresh) refresh.addEventListener('click', loadUsers);

    const newButton = document.getElementById('btn-new-user');
    if (newButton) newButton.addEventListener('click', function () { openUserModal(null); });
  }

  async function boot() {
    const session = await window.App.initShell();
    if (!session) return;
    if (!(await window.App.guard('users'))) return;

    local.actor = session.user;
    local.isSuper = session.user.role === 'superadministrador';

    if (!local.isSuper) {
      const storeWrap = document.getElementById('filter-store-wrap');
      const roleWrap = document.getElementById('filter-role-wrap');
      if (storeWrap) storeWrap.hidden = true;
      if (roleWrap) roleWrap.hidden = true;
      const help = document.getElementById('users-page-help');
      if (help) help.textContent = 'Gestiona únicamente los vendedores de ' + (session.user.store_name || 'tu tienda') + '.';
      const notice = document.getElementById('users-role-notice-text');
      if (notice) {
        notice.innerHTML =
          '<strong>Alcance del administrador:</strong> solo puedes crear, editar, desactivar y restablecer la clave de vendedores de tu tienda. No puedes gestionar administradores ni otras tiendas.';
      }
    }

    if (local.isSuper) {
      await loadStores();
    }

    bindFilters();
    bindTable();
    await loadUsers();
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
