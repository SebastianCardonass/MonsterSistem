/* Prueba de impresión: hoja térmica o etiqueta y registro del resultado */
(function (window, document) {
  'use strict';

  const params = new URLSearchParams(window.location.search);
  const type = params.get('type') === 'label_printer' ? 'label_printer' : 'thermal_printer';
  const rawWidth = Number(params.get('width'));
  const width = type === 'label_printer'
    ? 50
    : (rawWidth === 58 ? 58 : 80);
  const deviceName = (params.get('name') || '').trim() ||
    (type === 'label_printer' ? 'Impresora de etiquetas' : 'Impresora térmica');
  const auto = params.get('auto') === '1';
  const isLabel = type === 'label_printer';
  const local = { reported: false, printed: false };

  function el(id) {
    return document.getElementById(id);
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (char) {
      return {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;',
      }[char];
    });
  }

  function readCookie(name) {
    const prefix = name + '=';
    const parts = document.cookie ? document.cookie.split('; ') : [];
    for (const part of parts) {
      if (part.indexOf(prefix) === 0) {
        try {
          return decodeURIComponent(part.substring(prefix.length));
        } catch (error) {
          return part.substring(prefix.length);
        }
      }
    }
    return '';
  }

  function nowLabel() {
    try {
      return new Intl.DateTimeFormat('es-CO', {
        dateStyle: 'medium',
        timeStyle: 'short',
        timeZone: 'America/Bogota',
      }).format(new Date());
    } catch (error) {
      return new Date().toLocaleString('es-CO');
    }
  }

  function barcodeSvg(text, options) {
    if (window.Code128 && typeof window.Code128.renderSvg === 'function') {
      try {
        return window.Code128.renderSvg(text, options);
      } catch (error) {
        return '';
      }
    }
    return '';
  }

  function setStatus(message, kind) {
    const node = el('test-status');
    if (!node) return;
    node.textContent = message || '';
    node.className = 'device-test-status small' + (kind ? ' is-' + kind : '');
  }

  function renderThermal() {
    const barcode = barcodeSvg('TEST-' + width + '-MONSTER', {
      moduleWidth: width === 58 ? 1.2 : 1.5,
      height: 38,
      quietZone: 8,
    });
    const sheet = el('test-sheet');
    sheet.className = 'device-test-sheet is-thermal';
    sheet.innerHTML =
      '<div class="test-ticket' + (width === 58 ? ' is-58' : '') + '" style="--ticket-w:' + width + 'mm">' +
        '<div class="test-ticket-head">' +
          '<strong>MONSTER POS</strong>' +
          '<span>PRUEBA DE IMPRESIÓN</span>' +
        '</div>' +
        '<p class="test-ticket-center">Impresora térmica</p>' +
        '<p class="test-ticket-center test-ticket-device">' + escapeHtml(deviceName) + '</p>' +
        '<div class="test-ticket-rule"></div>' +
        '<div class="test-ticket-row"><span>Fecha</span><strong>' + escapeHtml(nowLabel()) + '</strong></div>' +
        '<div class="test-ticket-row"><span>Ancho</span><strong>' + width + ' mm</strong></div>' +
        '<div class="test-ticket-row"><span>Tipo</span><strong>Térmica</strong></div>' +
        '<div class="test-ticket-row total"><span>Estado</span><strong>PRUEBA OK</strong></div>' +
        '<div class="test-ticket-rule"></div>' +
        '<p class="test-ticket-center">Si lees este texto, la impresora está configurada y funciona.</p>' +
        (barcode ? '<div class="test-ticket-barcode">' + barcode + '</div>' : '') +
        '<p class="test-ticket-center test-ticket-code">TEST-' + width + '-MONSTER</p>' +
        '<p class="test-ticket-center test-ticket-foot">MONSTER · Sistema de gestión</p>' +
      '</div>';
  }

  function renderLabel() {
    const code = 'TEST-2026-0001';
    const barcode = barcodeSvg(code, {
      moduleWidth: 1.1,
      height: 40,
      quietZone: 8,
      fill: true,
    });
    const sheet = el('test-sheet');
    sheet.className = 'device-test-sheet is-label';
    sheet.innerHTML =
      '<div class="test-label" style="--label-w:50mm;--label-h:30mm">' +
        '<span class="label-brand">MONSTER</span>' +
        '<strong class="label-model">PRUEBA DE ETIQUETA</strong>' +
        '<span class="label-meta">' + escapeHtml(deviceName) + '</span>' +
        '<span class="label-imei">' + code + '</span>' +
        (barcode ? '<div class="test-label-barcode">' + barcode + '</div>' : '') +
      '</div>';
  }

  function applyPageStyle() {
    const style = el('test-page-style');
    if (!style) return;
    if (isLabel) {
      style.textContent = '@page { size: 50mm 30mm; margin: 0; }';
    } else {
      style.textContent = '@page { size: ' + width + 'mm auto; margin: 3mm; }';
    }
  }

  function setConfirmVisible(visible) {
    const button = el('btn-test-confirm');
    if (!button) return;
    button.hidden = !visible;
    button.disabled = false;
  }

  function printSheet() {
    local.printed = true;
    local.reported = false;
    setConfirmVisible(false);
    setStatus('Esperando el diálogo de impresión. Elige la impresora y confirma.');
    window.print();
  }

  async function reportTested() {
    if (local.reported) return;
    local.reported = true;
    const confirmButton = el('btn-test-confirm');
    if (confirmButton) confirmButton.disabled = true;
    const token = readCookie('monster_csrf');
    const headers = { 'Content-Type': 'application/json', Accept: 'application/json' };
    if (token) headers['X-CSRF-Token'] = token;
    try {
      const response = await window.fetch('/api/devices/' + encodeURIComponent(type) + '/tested', {
        method: 'POST',
        credentials: 'same-origin',
        headers: headers,
        body: JSON.stringify({
          connected: true,
          metadata: {
            test: 'print',
            width_mm: width,
            printed_at: new Date().toISOString(),
          },
        }),
      });
      if (response.status === 404) {
        local.reported = false;
        setStatus('La prueba se abrió, pero no hay una selección guardada. Vuelve a Dispositivos y guarda la impresora.', 'error');
        setConfirmVisible(true);
        return;
      }
      if (!response.ok) throw new Error('No se pudo registrar la prueba.');
      setConfirmVisible(false);
      setStatus('Prueba registrada. Si el papel salió correctamente, la impresora está lista.', 'ok');
    } catch (error) {
      local.reported = false;
      setStatus('La prueba se abrió, pero no se pudo registrar en el sistema. Revisa tu sesión.', 'error');
      setConfirmVisible(true);
    }
  }

  function bind() {
    const printButton = el('btn-test-print');
    if (printButton) printButton.addEventListener('click', printSheet);

    const confirmButton = el('btn-test-confirm');
    if (confirmButton) confirmButton.addEventListener('click', reportTested);

    const closeButton = el('btn-test-close');
    if (closeButton) {
      closeButton.addEventListener('click', function () {
        window.close();
        window.setTimeout(function () {
          if (!window.closed) window.location.href = '/dispositivos';
        }, 250);
      });
    }

    window.addEventListener('beforeprint', function () {
      local.printed = true;
    });
    window.addEventListener('afterprint', function () {
      if (!local.printed) return;
      setConfirmVisible(true);
      setStatus('Si la prueba salió correctamente, pulsa «La prueba salió bien» para registrarla.', 'ok');
    });
  }

  function boot() {
    document.title = (isLabel ? 'Prueba de etiqueta' : 'Prueba de impresión') + ' · MONSTER';
    const title = el('test-title');
    if (title) title.textContent = isLabel ? 'Impresora de etiquetas' : 'Impresora térmica';
    const name = el('test-device-name');
    if (name) name.textContent = deviceName;
    const help = el('test-help');
    if (help) {
      help.textContent = isLabel
        ? 'En el diálogo elige la impresora de etiquetas, tamaño 50 × 30 mm, escala 100 % y márgenes 0.'
        : 'En el diálogo elige la impresora térmica, ancho ' + width + ' mm, escala 100 % y márgenes mínimos.';
    }

    applyPageStyle();
    if (isLabel) renderLabel();
    else renderThermal();
    bind();
    setStatus('Listo. Pulsa Imprimir prueba para abrir el diálogo del sistema.');

    if (auto) {
      window.setTimeout(printSheet, 500);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
