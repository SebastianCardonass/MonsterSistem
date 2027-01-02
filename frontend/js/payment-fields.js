/* MONSTER - Forma de pago con desglose mixto, para formularios de cobro.
   Lo comparten Garantías y Apartados. */
(function (window, document) {
  'use strict';

  const App = window.App;
  const PARTS = [['efectivo', 'Efectivo'], ['transferencia', 'Transferencia'], ['tarjeta', 'Tarjeta']];

  function field(prefix, name) {
    return document.getElementById(prefix + '-' + name);
  }

  function amount(prefix, name) {
    return Number(field(prefix, name).value || 0);
  }

  function html(prefix) {
    return [
      '<div class="form-group">',
      '  <label for="' + prefix + '-method">Forma de pago</label>',
      '  <select id="' + prefix + '-method">',
      PARTS.map(function (part) {
        return '<option value="' + part[0] + '">' + part[1] + '</option>';
      }).join(''),
      '    <option value="mixto">Mixto</option>',
      '  </select>',
      '</div>',
      '<div class="form-group span-2" id="' + prefix + '-mixed" hidden>',
      '  <div class="form-grid">',
      PARTS.map(function (part) {
        return '<div class="form-group"><label for="' + prefix + '-' + part[0] + '">' + part[1] + '</label>' +
          '<input type="number" id="' + prefix + '-' + part[0] + '" min="0" step="any" inputmode="decimal"></div>';
      }).join(''),
      '  </div>',
      '</div>',
    ].join('');
  }

  function bind(prefix) {
    field(prefix, 'method').addEventListener('change', function () {
      field(prefix, 'mixed').hidden = field(prefix, 'method').value !== 'mixto';
    });
  }

  function reset(prefix) {
    field(prefix, 'method').value = 'efectivo';
    field(prefix, 'mixed').hidden = true;
    PARTS.forEach(function (part) { field(prefix, part[0]).value = ''; });
  }

  /* Devuelve { error } o { payment_method, payment_breakdown }. */
  function read(prefix, total) {
    const method = field(prefix, 'method').value;
    if (method !== 'mixto') return { payment_method: method };
    const breakdown = {};
    let sum = 0;
    PARTS.forEach(function (part) {
      const value = amount(prefix, part[0]);
      if (value > 0) {
        breakdown[part[0]] = value;
        sum += Math.round(value * 100);
      }
    });
    if (Object.keys(breakdown).length < 2) {
      return { error: 'El pago mixto necesita al menos dos métodos con valor.' };
    }
    if (sum !== Math.round(total * 100)) {
      return { error: 'El desglose debe sumar exactamente ' + App.formatMoney(total) + '.' };
    }
    return { payment_method: method, payment_breakdown: breakdown };
  }

  window.PaymentFields = { html: html, bind: bind, reset: reset, read: read };
})(window, document);
