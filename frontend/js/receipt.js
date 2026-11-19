/* Comprobante imprimible: botones y autoimpresión opcional */
(function (window, document) {
  'use strict';

  function init() {
    const printButton = document.getElementById('btn-print-receipt');
    if (printButton) {
      printButton.addEventListener('click', function () {
        window.print();
      });
    }
    const closeButton = document.getElementById('btn-close-receipt');
    if (closeButton) {
      closeButton.addEventListener('click', function () {
        window.close();
      });
    }
    document.querySelectorAll('[data-ticket-width]').forEach(function (button) {
      button.addEventListener('click', function () {
        const width = button.getAttribute('data-ticket-width');
        if (!width) return;
        const params = new URLSearchParams(window.location.search);
        params.set('width', width);
        params.delete('auto');
        window.location.search = params.toString();
      });
    });
    const params = new URLSearchParams(window.location.search);
    if (params.get('auto') === '1') {
      window.setTimeout(function () {
        window.print();
      }, 350);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})(window, document);
