/* Página sin conexión: reintentar y recargar al volver la red */
(function (window, document) {
  'use strict';

  function reload() {
    window.location.reload();
  }

  function init() {
    const button = document.getElementById('btn-offline-retry');
    if (button) button.addEventListener('click', reload);
    window.addEventListener('online', reload);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})(window, document);
