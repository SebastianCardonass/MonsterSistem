/* Alertas globales: mantenimientos vencidos y préstamos antiguos */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    loading: false,
    timer: null,
    registered: false,
  };

  function escape(value) {
    return App.escapeHtml(value);
  }

  function canAlerts() {
    return App.can('alerts');
  }

  function alertQuery() {
    return App.withStoreQuery('/api/alerts');
  }

  async function refreshBadge() {
    if (!canAlerts()) {
      App.setAlertCount(0);
      return null;
    }
    try {
      const summary = await App.api(App.withStoreQuery('/api/alerts/summary'), { background: true });
      App.setAlertCount(summary ? summary.total : 0);
      return summary;
    } catch (error) {
      if (error && error.status === 401) return null;
      return null;
    }
  }

  function alertCard(alert) {
    const statusClass = alert.status === 'contactado' ? 'badge-info' : 'badge-warning';
    const postponed = alert.postponed_until
      ? '<p class="alert-meta">Pospuesto hasta ' + escape(App.formatDateTime(alert.postponed_until)) + '</p>'
      : '';
    const note = alert.note
      ? '<p class="alert-note">Nota: ' + escape(alert.note) + '</p>'
      : '';
    const store = alert.store_name
      ? '<span class="alert-store">' + escape(alert.store_name) + '</span>'
      : '';
    return [
      '<article class="alert-card alert-' + escape(alert.alert_type) + '">',
      '  <div class="alert-card-head">',
      '    <div>',
      '      <span class="alert-kind">' + escape(App.alertTypeLabel(alert.alert_type)) + '</span>',
      '      <strong>' + escape(alert.title) + '</strong>',
      '    </div>',
      '    <span class="badge ' + statusClass + '">' + escape(App.alertStatusLabel(alert.status)) + '</span>',
      '  </div>',
      '  <p class="alert-subtitle">' + escape(alert.subtitle || '') + '</p>',
      '  <p class="alert-detail">' + escape(alert.detail || '') + '</p>',
      '  <div class="alert-card-foot">',
      '    <div class="alert-tags">' + store + postponed + '</div>',
      '    <div class="alert-actions">',
      '      <button type="button" class="btn btn-ghost btn-sm" data-alert-action="open" data-alert-type="' +
        escape(alert.alert_type) + '" data-alert-key="' + escape(alert.alert_key) + '">Abrir</button>',
      '      <button type="button" class="btn btn-ghost btn-sm" data-alert-action="contact" data-alert-type="' +
        escape(alert.alert_type) + '" data-alert-key="' + escape(alert.alert_key) + '">Contactar</button>',
      '      <button type="button" class="btn btn-ghost btn-sm" data-alert-action="postpone" data-alert-type="' +
        escape(alert.alert_type) + '" data-alert-key="' + escape(alert.alert_key) + '">Posponer</button>',
      '      <button type="button" class="btn btn-primary btn-sm" data-alert-action="resolve" data-alert-type="' +
        escape(alert.alert_type) + '" data-alert-key="' + escape(alert.alert_key) + '">Resolver</button>',
      '    </div>',
      '  </div>',
      note,
      '</article>',
    ].join('');
  }

  function countLabel(count, singular, plural) {
    return Number(count) + ' ' + (Number(count) === 1 ? singular : plural);
  }

  function alertsHtml(data) {
    const maintenance = (data.maintenance || []).map(alertCard).join('');
    const loans = (data.loans || []).map(alertCard).join('');
    if (!maintenance && !loans) {
      return [
        '<div class="empty-state alert-empty">',
        '  <strong>Todo al día</strong>',
        '  <p>No hay mantenimientos vencidos ni préstamos antiguos en el alcance seleccionado.</p>',
        '</div>',
      ].join('');
    }
    return [
      '<div class="alert-summary">',
      '  <span class="badge badge-warning">' +
        countLabel(data.maintenance_count || 0, 'mantenimiento', 'mantenimientos') + '</span>',
      '  <span class="badge badge-info">' +
        countLabel(data.loan_count || 0, 'préstamo', 'préstamos') + '</span>',
      '  <span class="muted xs">Alerta de préstamos desde ' + Number(data.loan_alert_days || 5) + ' días</span>',
      '</div>',
      maintenance
        ? '<h3 class="alert-section-title">Mantenimientos vencidos</h3><div class="alert-list">' + maintenance + '</div>'
        : '',
      loans
        ? '<h3 class="alert-section-title">Préstamos antiguos</h3><div class="alert-list">' + loans + '</div>'
        : '',
    ].join('');
  }

  function findAlert(type, key) {
    return (local.alerts || []).find(function (alert) {
      return alert.alert_type === type && alert.alert_key === key;
    });
  }

  function reloadSoon() {
    window.setTimeout(function () {
      refreshBadge();
      openAlerts().catch(function () { /* silencio */ });
    }, 160);
  }

  function promptContact(alert, submit) {
    return App.formFire({
      icon: 'question',
      title: 'Registrar contacto',
      html: '<p class="small muted">' + escape(alert.title) + '</p>' +
        '<p class="small">Escribe qué respondió el técnico o la persona responsable.</p>',
      input: 'textarea',
      inputPlaceholder: 'Ej.: El técnico confirmó que entrega mañana.',
      inputAttributes: { maxlength: '500', 'aria-label': 'Nota de contacto' },
      showCancelButton: true,
      confirmButtonText: 'Guardar contacto',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function (value) {
        const note = String(value || '').trim();
        if (note.length < 3) {
          window.Swal.showValidationMessage('Escribe una nota de al menos 3 caracteres.');
          return false;
        }
        return note;
      },
    }, submit).then(function (result) {
      return !!result.isConfirmed;
    });
  }

  function promptPostpone(alert, submit) {
    const now = new Date();
    now.setMinutes(now.getMinutes() + 60);
    const pad = function (value) { return String(value).padStart(2, '0'); };
    const localValue = now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate()) +
      'T' + pad(now.getHours()) + ':' + pad(now.getMinutes());

    return App.formFire({
      icon: 'question',
      title: 'Posponer alerta',
      html: [
        '<p class="small muted">' + escape(alert.title) + '</p>',
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label for="alert-postpone-date">Nueva fecha y hora</label>',
        '    <input type="datetime-local" id="alert-postpone-date" value="' + localValue + '">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="alert-postpone-note">Nota (opcional)</label>',
        '    <textarea id="alert-postpone-note" maxlength="500" placeholder="Motivo del aplazamiento"></textarea>',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Posponer',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const value = document.getElementById('alert-postpone-date').value;
        if (!value) {
          window.Swal.showValidationMessage('Selecciona la nueva fecha y hora.');
          return false;
        }
        const date = new Date(value);
        if (Number.isNaN(date.getTime()) || date.getTime() <= Date.now()) {
          window.Swal.showValidationMessage('La fecha debe ser posterior a la actual.');
          return false;
        }
        return {
          postponed_until: date.toISOString(),
          note: (document.getElementById('alert-postpone-note').value || '').trim(),
        };
      },
    }, submit).then(function (result) {
      return !!result.isConfirmed;
    });
  }

  function sendState(alert, status, extra) {
    const body = Object.assign(
      { alert_type: alert.alert_type, alert_key: alert.alert_key, status: status },
      extra || {}
    );
    return App.api('/api/alerts/state', { method: 'POST', body: body });
  }

  async function stateSaved() {
    App.toast('Alerta actualizada.', 'success');
    await refreshBadge();
    reloadSoon();
  }

  async function saveState(alert, status, extra) {
    App.loading('Actualizando alerta…');
    try {
      await sendState(alert, status, extra);
      App.closeLoading();
      await stateSaved();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  function handleAction(type, key, action) {
    const alert = findAlert(type, key);
    if (!alert) return;

    if (action === 'open') {
      window.Swal.close();
      window.location.href = alert.url || '/home';
      return;
    }

    if (action === 'contact') {
      window.Swal.close();
      promptContact(alert, function (note) {
        return sendState(alert, 'contactado', { note: note });
      }).then(function (saved) {
        if (saved) stateSaved();
      });
      return;
    }

    if (action === 'postpone') {
      window.Swal.close();
      promptPostpone(alert, function (payload) {
        return sendState(alert, 'pospuesto', payload);
      }).then(function (saved) {
        if (saved) stateSaved();
      });
      return;
    }

    if (action === 'resolve') {
      window.Swal.close();
      App.confirm({
        icon: 'question',
        title: 'Resolver alerta',
        text: 'La alerta de "' + alert.title + '" dejará de mostrarse en tu panel.',
        confirmText: 'Sí, resolver',
      }).then(function (confirmed) {
        if (!confirmed) return;
        saveState(alert, 'resuelto', {});
      });
    }
  }

  function bindModalActions() {
    const container = document.querySelector('.swal2-html-container');
    if (!container) return;
    container.addEventListener('click', function (event) {
      const button = event.target.closest('button[data-alert-action]');
      if (!button) return;
      handleAction(
        button.getAttribute('data-alert-type'),
        button.getAttribute('data-alert-key'),
        button.getAttribute('data-alert-action')
      );
    });
  }

  async function openAlerts() {
    if (!canAlerts()) {
      await App.fire({
        icon: 'info',
        title: 'Alertas',
        text: 'Tu rol no tiene acceso a las alertas.',
        confirmButtonText: 'Entendido',
      });
      return;
    }
    if (local.loading) return;
    local.loading = true;
    try {
      const data = await App.api(alertQuery());
      local.alerts = (data.maintenance || []).concat(data.loans || []);
      App.setAlertCount(data.total || 0);
      const result = await App.fire({
        title: 'Alertas',
        html: alertsHtml(data),
        width: 760,
        showCancelButton: true,
        confirmButtonText: 'Actualizar',
        cancelButtonText: 'Cerrar',
        reverseButtons: true,
        didOpen: bindModalActions,
      });
      local.loading = false;
      if (result && result.isConfirmed) {
        await openAlerts();
      }
    } catch (error) {
      await App.showError(error);
    } finally {
      local.loading = false;
    }
  }

  function scheduleRefresh() {
    if (local.timer) window.clearInterval(local.timer);
    local.timer = window.setInterval(function () {
      if (document.visibilityState === 'visible') refreshBadge();
    }, 60000);
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!local.registered) {
      local.registered = true;
      App.registerAlertsHandler(openAlerts);
      document.addEventListener('monster:store-changed', function () {
        refreshBadge();
      });
      document.addEventListener('visibilitychange', function () {
        if (document.visibilityState === 'visible') refreshBadge();
      });
      scheduleRefresh();
    }
    await refreshBadge();
  }

  window.AppAlerts = { refresh: refreshBadge, open: openAlerts };
  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
