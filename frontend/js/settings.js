/* Configuración: ancho de ticket, garantía y etiqueta predeterminada */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    settings: null,
    saving: false,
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

  function scopeQuery() {
    const id = storeId();
    return id ? '?store_id=' + encodeURIComponent(id) : '';
  }

  function widthInputs() {
    return Array.from(document.querySelectorAll('input[name="ticket-width"]'));
  }

  function selectedWidth() {
    const input = document.querySelector('input[name="ticket-width"]:checked');
    const width = input ? Number(input.value) : 80;
    return width === 58 ? 58 : 80;
  }

  function findSize(code) {
    if (!local.settings) return null;
    return local.settings.label_sizes.find(function (size) {
      return size.code === code;
    }) || local.settings.label_sizes[0];
  }

  // -----------------------------------------------------------------------
  // Vista
  // -----------------------------------------------------------------------
  function updateWarrantyCount() {
    const field = el('settings-warranty');
    if (!field) return;
    setText('settings-warranty-count', field.value.length + '/' + field.maxLength);
  }

  function updateLabelHint() {
    const size = findSize(el('settings-label-size').value);
    if (!size) {
      setText('settings-label-hint', '—');
      return;
    }
    setText('settings-label-hint', size.label + ' · se usará al abrir Etiquetas.');
  }

  function updatePreview() {
    const width = selectedWidth();
    const box = el('ticket-preview');
    if (box) {
      box.style.setProperty('--preview-w', width + 'mm');
      box.classList.toggle('is-narrow', width === 58);
    }
    setText('settings-preview-width', width + ' mm');

    const warranty = (el('settings-warranty').value || '').trim();
    const preview = el('ticket-preview-warranty');
    if (preview) {
      preview.textContent = warranty || 'Sin texto de garantía.';
      preview.classList.toggle('is-empty', !warranty);
    }
  }

  function render(settings) {
    local.settings = settings;
    const width = Number(settings.ticket_width_mm) === 58 ? 58 : 80;
    widthInputs().forEach(function (input) {
      input.checked = Number(input.value) === width;
    });

    const warranty = el('settings-warranty');
    if (warranty) warranty.value = settings.warranty_text || '';
    updateWarrantyCount();

    const warrantyDays = el('settings-warranty-days');
    if (warrantyDays) {
      warrantyDays.value = String(settings.warranty_days || (settings.defaults || {}).warranty_days || 365);
    }

    const scope = el('settings-scope');
    if (scope) {
      scope.textContent = settings.is_global
        ? 'Global · todas las tiendas'
        : (settings.scope_store_name || 'Tienda');
      scope.className = 'badge ' + (settings.is_global ? 'badge-info' : 'badge-active');
    }

    const labelSelect = el('settings-label-size');
    if (labelSelect) {
      labelSelect.innerHTML = (settings.label_sizes || []).map(function (size) {
        return '<option value="' + App.escapeHtml(size.code) + '">' +
          App.escapeHtml(size.label) + '</option>';
      }).join('');
      labelSelect.value = settings.label_size;
      updateLabelHint();
    }

    const sampleButton = el('btn-open-receipt-example');
    if (sampleButton) {
      const hasSale = Boolean(settings.sample_sale_id);
      sampleButton.disabled = !hasSale;
      sampleButton.dataset.saleId = hasSale ? String(settings.sample_sale_id) : '';
      sampleButton.title = hasSale
        ? 'Abre un comprobante real con el ancho seleccionado'
        : 'No hay ventas completadas en esta tienda.';
    }

    updatePreview();
    setText('settings-status', '');
  }

  // -----------------------------------------------------------------------
  // Datos
  // -----------------------------------------------------------------------
  async function loadSettings() {
    const settings = await App.api('/api/settings/print' + scopeQuery());
    render(settings);
    return settings;
  }

  function setSaving(saving) {
    local.saving = saving;
    ['btn-save-print', 'btn-save-label', 'btn-settings-refresh'].forEach(function (id) {
      const button = el(id);
      if (button) button.disabled = saving;
    });
  }

  function setStatus(message, kind) {
    const node = el('settings-status');
    if (!node) return;
    node.textContent = message || '';
    node.className = 'form-hint' + (kind ? ' is-' + kind : '');
  }

  async function savePrint(event) {
    if (event) event.preventDefault();
    if (local.saving) return;
    const days = Math.round(Number(el('settings-warranty-days').value || 0));
    if (!Number.isFinite(days) || days < 1 || days > 3650) {
      setStatus('Los días de garantía deben estar entre 1 y 3650.', 'error');
      return;
    }
    setSaving(true);
    setStatus('Guardando…');
    try {
      const settings = await App.api('/api/settings/print' + scopeQuery(), {
        method: 'PUT',
        body: {
          ticket_width_mm: selectedWidth(),
          warranty_text: (el('settings-warranty').value || '').trim(),
          warranty_days: Math.round(Number(el('settings-warranty-days').value || 0)),
        },
      });
      render(settings);
      setStatus('Configuración de impresión guardada.', 'ok');
      App.toast('Impresión actualizada.', 'success');
    } catch (error) {
      setStatus('No se pudo guardar. Revisa los datos.', 'error');
      await App.showError(error);
    } finally {
      setSaving(false);
    }
  }

  async function saveLabel() {
    if (local.saving) return;
    const size = el('settings-label-size').value;
    setSaving(true);
    setStatus('Guardando…');
    try {
      const settings = await App.api('/api/settings/print' + scopeQuery(), {
        method: 'PUT',
        body: { label_size: size },
      });
      render(settings);
      setStatus('Tamaño de etiqueta guardado.', 'ok');
      App.toast('Etiqueta predeterminada actualizada.', 'success');
    } catch (error) {
      setStatus('No se pudo guardar. Revisa los datos.', 'error');
      await App.showError(error);
    } finally {
      setSaving(false);
    }
  }

  function openSampleReceipt() {
    const button = el('btn-open-receipt-example');
    const saleId = button && button.dataset.saleId;
    if (!saleId) {
      App.fire({
        icon: 'info',
        title: 'Sin ventas todavía',
        text: 'Registra una venta completada para probar el comprobante.',
      });
      return;
    }
    window.open(
      '/ventas/' + encodeURIComponent(saleId) + '/comprobante?width=' + selectedWidth(),
      '_blank',
      'noopener'
    );
  }

  // -----------------------------------------------------------------------
  // Telegram
  // -----------------------------------------------------------------------
  function showButton(id, visible) {
    const button = el(id);
    if (button) button.hidden = !visible;
  }

  function renderTelegram(status) {
    const badge = el('telegram-badge');
    let message;
    if (!status.configured) {
      message = 'El bot todavía no está configurado en el servidor.';
    } else if (status.linked) {
      message = 'Vinculado' + (status.telegram_username ? ' como @' + status.telegram_username : '') +
        '. Recibes avisos de ' + (status.scope || 'tu tienda').toLowerCase() + '.';
    } else {
      message = 'Pulsa «Vincular Telegram», abre el enlace en tu celular y toca Iniciar en el bot.';
    }
    setText('telegram-status', message);
    if (badge) {
      badge.textContent = status.linked ? 'Vinculado' : 'Sin vincular';
      badge.className = 'badge ' + (status.linked ? 'badge-active' : 'badge-info');
    }
    showButton('btn-telegram-link', status.configured);
    const linkButton = el('btn-telegram-link');
    if (linkButton) linkButton.textContent = status.linked ? 'Vincular otro chat' : 'Vincular Telegram';
    showButton('btn-telegram-test', status.configured && status.linked);
    showButton('btn-telegram-unlink', status.linked);
    const hint = el('telegram-hint');
    if (hint) {
      hint.textContent = 'Cada administrador vincula su propio chat. El superadministrador recibe los avisos de todas las tiendas.';
    }
  }

  async function loadTelegram() {
    if (!el('telegram-card')) return;
    try {
      renderTelegram(await App.api('/api/telegram/link'));
    } catch (error) {
      setText('telegram-status', 'No se pudo consultar el estado de Telegram.');
    }
  }

  async function linkTelegram() {
    const button = el('btn-telegram-link');
    if (button) button.disabled = true;
    try {
      const result = await App.api('/api/telegram/link', { method: 'POST' });
      window.open(result.url, '_blank', 'noopener');
      setText(
        'telegram-status',
        'Se abrió Telegram. Toca Iniciar en @' + result.bot_username +
          '. El enlace vence en ' + result.expires_in_minutes + ' minutos.'
      );
      const hint = el('telegram-hint');
      if (hint) {
        hint.innerHTML = 'Si no se abrió, usa este enlace: <a href="' + App.escapeHtml(result.url) +
          '" target="_blank" rel="noopener">' + App.escapeHtml(result.url) + '</a>';
      }
      pollTelegram(0);
    } catch (error) {
      await App.showError(error);
    } finally {
      if (button) button.disabled = false;
    }
  }

  // Revisa unos minutos si el chat ya quedó vinculado, sin recargar la página.
  function pollTelegram(attempt) {
    if (attempt > 40) return;
    window.setTimeout(async function () {
      try {
        const status = await App.api('/api/telegram/link');
        if (status.linked && status.linked_at && Date.now() - Date.parse(status.linked_at) < 20 * 60 * 1000) {
          renderTelegram(status);
          App.toast('Telegram vinculado.', 'success');
          return;
        }
      } catch (error) {
        return;
      }
      pollTelegram(attempt + 1);
    }, 5000);
  }

  async function testTelegram() {
    try {
      await App.api('/api/telegram/test', { method: 'POST' });
      App.toast('Mensaje de prueba enviado.', 'success');
    } catch (error) {
      await App.showError(error);
    }
  }

  async function unlinkTelegram() {
    try {
      renderTelegram(await App.api('/api/telegram/link', { method: 'DELETE' }));
      App.toast('Telegram desvinculado.', 'success');
    } catch (error) {
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Eventos
  // -----------------------------------------------------------------------
  function bindEvents() {
    const form = el('settings-print-form');
    if (form) form.addEventListener('submit', savePrint);

    const saveLabelButton = el('btn-save-label');
    if (saveLabelButton) saveLabelButton.addEventListener('click', saveLabel);

    const refresh = el('btn-settings-refresh');
    if (refresh) {
      refresh.addEventListener('click', function () {
        loadSettings().catch(App.showError);
      });
    }

    const sample = el('btn-open-receipt-example');
    if (sample) sample.addEventListener('click', openSampleReceipt);

    widthInputs().forEach(function (input) {
      input.addEventListener('change', updatePreview);
    });

    const warranty = el('settings-warranty');
    if (warranty) {
      warranty.addEventListener('input', App.debounce(function () {
        updateWarrantyCount();
        updatePreview();
      }, 120));
    }

    const labelSelect = el('settings-label-size');
    if (labelSelect) labelSelect.addEventListener('change', updateLabelHint);

    [
      ['btn-telegram-link', linkTelegram],
      ['btn-telegram-test', testTelegram],
      ['btn-telegram-unlink', unlinkTelegram],
    ].forEach(function (pair) {
      const button = el(pair[0]);
      if (button) button.addEventListener('click', pair[1]);
    });
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('settings'))) return;

    try {
      await App.initStorePicker('settings-store', function () {
        loadSettings().catch(App.showError);
      });
      bindEvents();
      loadTelegram();
      await loadSettings();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
