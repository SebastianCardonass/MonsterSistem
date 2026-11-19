/* Panel de inicio (Fase 1) */
(function (window, document) {
  'use strict';

  function setText(id, value) {
    const el = document.getElementById(id);
    if (el) el.textContent = value == null || value === '' ? '—' : value;
  }

  /* "PostgreSQL 16.15, compiled by Visual C++ ..." -> "16.15" */
  function shortDatabaseVersion(value) {
    if (!value) return value;
    return String(value).split(',')[0].replace(/^PostgreSQL\s+/i, '').trim();
  }

  function renderSession() {
    const user = window.App.state.user;
    if (!user) return;
    setText('dashboard-user-name', user.full_name);
    setText('dashboard-user-email', user.email);
    setText('dashboard-user-role', window.App.roleLabel(user.role));
    setText('dashboard-store', user.store_name || (user.role === 'superadministrador' ? 'Todas las tiendas' : '—'));
    setText('dashboard-last-login', window.App.formatDateTime(user.last_login_at));
    setText('dashboard-user-since', window.App.formatDateTime(user.created_at, true));

    const help = document.getElementById('users-card-help');
    if (help) {
      help.textContent =
        user.role === 'superadministrador'
          ? 'Crea administradores y vendedores para cualquier tienda, o nuevos superadministradores.'
          : 'Crea y administra los vendedores de tu tienda. No puedes gestionar otras tiendas.';
    }
  }

  async function loadHealth() {
    const status = document.getElementById('health-status');
    const database = document.getElementById('health-database');
    const serverTime = document.getElementById('health-server-time');
    const version = document.getElementById('health-version');
    const button = document.getElementById('btn-health-refresh');

    if (status) {
      status.className = 'badge';
      status.innerHTML = '<span class="status-dot"></span>Comprobando…';
    }
    if (button) button.disabled = true;

    try {
      const data = await window.App.api('/api/health');
      if (status) {
        status.className = 'badge badge-active';
        status.innerHTML = '<span class="status-dot ok"></span>Conectada';
      }
      setText('health-database', data.engine === 'postgresql' ? 'PostgreSQL' : data.engine);
      setText('health-server-time', window.App.formatDateTime(data.server_time));
      setText('health-version', shortDatabaseVersion(data.database_version));
      const versionEl = document.getElementById('health-version');
      if (versionEl) versionEl.title = data.database_version || '';
    } catch (error) {
      if (status) {
        status.className = 'badge badge-inactive';
        status.innerHTML = '<span class="status-dot error"></span>Sin conexión';
      }
      setText('health-database', '—');
      setText('health-server-time', '—');
      setText('health-version', error.message || 'No se pudo verificar la base de datos.');
    } finally {
      if (button) button.disabled = false;
    }
  }

  async function changePassword() {
    const result = await window.App.fire({
      title: 'Cambiar contraseña',
      html: [
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label for="change-current-password">Contraseña actual</label>',
        '    <input type="password" id="change-current-password" autocomplete="current-password">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="change-new-password">Nueva contraseña</label>',
        '    <input type="password" id="change-new-password" autocomplete="new-password">',
        '    <span class="form-hint">Mínimo 10 caracteres, con letras y números.</span>',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="change-confirm-password">Repetir nueva contraseña</label>',
        '    <input type="password" id="change-confirm-password" autocomplete="new-password">',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Actualizar',
      cancelButtonText: 'Cancelar',
      focusConfirm: false,
      preConfirm: function () {
        const current = document.getElementById('change-current-password').value;
        const next = document.getElementById('change-new-password').value;
        const confirm = document.getElementById('change-confirm-password').value;
        if (!current || !next || !confirm) {
          window.Swal.showValidationMessage('Completa los tres campos.');
          return false;
        }
        if (next.length < 10) {
          window.Swal.showValidationMessage('La nueva contraseña debe tener al menos 10 caracteres.');
          return false;
        }
        if (!/[A-Za-z]/.test(next) || !/[0-9]/.test(next)) {
          window.Swal.showValidationMessage('La nueva contraseña debe incluir letras y números.');
          return false;
        }
        if (next !== confirm) {
          window.Swal.showValidationMessage('Las contraseñas nuevas no coinciden.');
          return false;
        }
        return { current_password: current, new_password: next };
      },
    });

    if (!result.isConfirmed || !result.value) return;
    window.App.loading('Actualizando contraseña…');
    try {
      await window.App.api('/api/auth/change-password', {
        method: 'POST',
        body: result.value,
      });
      window.App.closeLoading();
      window.App.toast('Contraseña actualizada.', 'success');
    } catch (error) {
      window.App.closeLoading();
      await window.App.showError(error);
    }
  }

  async function boot() {
    const session = await window.App.initShell();
    if (!session) return;
    if (!(await window.App.guard('dashboard'))) return;

    renderSession();
    loadHealth();

    const refresh = document.getElementById('btn-health-refresh');
    if (refresh) refresh.addEventListener('click', loadHealth);

    const change = document.getElementById('btn-change-password');
    if (change) change.addEventListener('click', changePassword);
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
