/* MONSTER - PWA: service worker, instalación y avisos de conexión */
(function (window, document) {
  'use strict';

  const state = {
    deferredPrompt: null,
    refreshing: false,
  };

  function app() {
    return window.App || null;
  }

  function toast(message, icon) {
    const App = app();
    if (App && typeof App.toast === 'function') {
      App.toast(message, icon);
    }
  }

  function fire(options) {
    const App = app();
    if (App && typeof App.fire === 'function') {
      return App.fire(options);
    }
    if (options && options.text) window.alert(options.text);
    return Promise.resolve({ isConfirmed: true });
  }

  function isStandalone() {
    return (
      (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) ||
      window.navigator.standalone === true
    );
  }

  // -----------------------------------------------------------------------
  // Instalación
  // -----------------------------------------------------------------------
  function ensureInstallButton() {
    const footer = document.querySelector('.sidebar-footer');
    if (!footer) return null;
    let button = document.getElementById('btn-install-app');
    if (!button) {
      button = document.createElement('button');
      button.type = 'button';
      button.id = 'btn-install-app';
      button.className = 'btn btn-ghost btn-sm install-app-btn';
      button.innerHTML =
        '<svg viewBox="0 0 24 24" aria-hidden="true">' +
        '<path d="M12 3v12m0 0 4-4m-4 4-4-4"/>' +
        '<path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/></svg>' +
        '<span>Instalar app</span>';
      button.addEventListener('click', installApp);
      footer.insertBefore(button, footer.firstChild);
    }
    updateInstallButton();
    return button;
  }

  function updateInstallButton() {
    const button = document.getElementById('btn-install-app');
    if (!button) return;
    button.hidden = isStandalone();
  }

  function installApp() {
    if (state.deferredPrompt) {
      const prompt = state.deferredPrompt;
      state.deferredPrompt = null;
      prompt.prompt();
      prompt.userChoice
        .then(function (choice) {
          if (choice && choice.outcome === 'accepted') {
            toast('Instalando MONSTER…', 'success');
          }
          updateInstallButton();
        })
        .catch(function () {
          updateInstallButton();
        });
      return;
    }
    if (isStandalone()) {
      toast('MONSTER ya está instalada en este dispositivo.', 'info');
      return;
    }
    const ua = window.navigator.userAgent || '';
    if (/iphone|ipad|ipod/i.test(ua)) {
      fire({
        icon: 'info',
        title: 'Instalar en iPhone o iPad',
        html:
          '<ol class="install-steps">' +
          '<li>Abre esta página en <strong>Safari</strong>.</li>' +
          '<li>Toca el botón <strong>Compartir</strong> (cuadrado con flecha).</li>' +
          '<li>Elige <strong>Agregar a pantalla de inicio</strong>.</li>' +
          '<li>Confirma con <strong>Agregar</strong>.</li>' +
          '</ol>',
        confirmButtonText: 'Entendido',
      });
      return;
    }
    fire({
      icon: 'info',
      title: 'Instalar MONSTER',
      html:
        '<p>Abre el menú del navegador y elige <strong>Instalar aplicación</strong> ' +
        'o <strong>Agregar a pantalla principal</strong>.</p>',
      confirmButtonText: 'Entendido',
    });
  }

  // -----------------------------------------------------------------------
  // Service worker
  // -----------------------------------------------------------------------
  function registerServiceWorker() {
    if (!('serviceWorker' in window.navigator) || !window.isSecureContext) return;
    window.navigator.serviceWorker
      .register('/sw.js', { scope: '/' })
      .then(function (registration) {
        document.documentElement.setAttribute('data-pwa', 'registered');
        if (registration.waiting) showUpdateBar(registration);
        registration.addEventListener('updatefound', function () {
          const worker = registration.installing;
          if (!worker) return;
          worker.addEventListener('statechange', function () {
            if (worker.state === 'installed') showUpdateBar(registration);
          });
        });
      })
      .catch(function () {
        document.documentElement.setAttribute('data-pwa', 'unsupported');
      });
  }

  function showUpdateBar(registration) {
    if (!window.navigator.serviceWorker.controller) return;
    if (document.getElementById('pwa-update')) return;
    const bar = document.createElement('div');
    bar.id = 'pwa-update';
    bar.className = 'pwa-update';
    bar.setAttribute('role', 'status');
    bar.innerHTML =
      '<span>Hay una nueva versión de MONSTER.</span>' +
      '<button class="btn btn-primary btn-sm" id="btn-pwa-update" type="button">Actualizar</button>';
    document.body.appendChild(bar);
    const button = document.getElementById('btn-pwa-update');
    if (button) {
      button.addEventListener('click', function () {
        button.disabled = true;
        button.textContent = 'Actualizando…';
        state.refreshing = true;
        if (registration.waiting) {
          registration.waiting.postMessage({ type: 'SKIP_WAITING' });
        } else {
          window.location.reload();
        }
      });
    }
  }

  // -----------------------------------------------------------------------
  // Conexión
  // -----------------------------------------------------------------------
  function ensureOfflineBanner() {
    let banner = document.getElementById('offline-banner');
    if (!banner) {
      banner = document.createElement('div');
      banner.id = 'offline-banner';
      banner.className = 'offline-banner';
      banner.setAttribute('role', 'status');
      banner.setAttribute('aria-live', 'polite');
      banner.innerHTML =
        '<strong>Sin conexión</strong>' +
        '<span>Revisa tu red. Los datos se actualizarán al reconectar.</span>';
      document.body.appendChild(banner);
    }
    banner.hidden = window.navigator.onLine !== false;
    return banner;
  }

  function bindConnectionEvents() {
    const banner = ensureOfflineBanner();
    window.addEventListener('offline', function () {
      banner.hidden = false;
    });
    window.addEventListener('online', function () {
      banner.hidden = true;
      toast('Conexión restablecida.', 'success');
    });
  }

  function init() {
    registerServiceWorker();
    bindConnectionEvents();
    ensureInstallButton();
    updateInstallButton();

    window.addEventListener('beforeinstallprompt', function (event) {
      event.preventDefault();
      state.deferredPrompt = event;
      updateInstallButton();
    });
    window.addEventListener('appinstalled', function () {
      state.deferredPrompt = null;
      toast('MONSTER quedó instalada.', 'success');
      updateInstallButton();
    });

    if (window.navigator.serviceWorker) {
      window.navigator.serviceWorker.addEventListener('controllerchange', function () {
        if (!state.refreshing) return;
        state.refreshing = false;
        window.location.reload();
      });
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.MonsterPwa = {
    isStandalone: isStandalone,
    install: installApp,
    state: state,
  };
})(window, document);
