/*
 * MONSTER - utilidades globales del frontend.
 * Sin frameworks: API fetch, sesión, permisos, formato y helpers de UI.
 */
(function (window, document) {
  'use strict';

  const CSRF_COOKIE = 'monster_csrf';
  const CSRF_STORAGE = 'monster_csrf';
  const state = {
    user: null,
    permissions: [],
    csrf: null,
    config: {
      timezone: 'America/Bogota',
      currency: 'COP',
      loan_alert_days: 5,
      ticket_width_mm: 80,
    },
    shellReady: false,
    alertsHandler: null,
    storeId: null,
    stores: [],
    openForm: null,
    loggedOut: false,
  };

  const ACTIVE_STORE_STORAGE = 'monster_active_store';
  const SIDEBAR_STORAGE = 'monster_sidebar_collapsed';

  function readSidebarPreference() {
    try {
      return window.localStorage.getItem(SIDEBAR_STORAGE) === '1';
    } catch (error) {
      return false;
    }
  }

  function saveSidebarPreference(collapsed) {
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE, collapsed ? '1' : '0');
    } catch (error) {
      /* Sin persistencia: el menú sigue funcionando en la sesión actual. */
    }
  }

  // Se aplica antes de pintar la sesión para que el menú no parpadee al cargar.
  if (document.body) {
    document.body.classList.toggle('sidebar-collapsed', readSidebarPreference());
  }

  class ApiError extends Error {
    constructor(message, status, errors) {
      super(message);
      this.name = 'ApiError';
      this.status = status || 0;
      this.errors = errors || {};
    }
  }

  // -----------------------------------------------------------------------
  // Cookies / CSRF
  // -----------------------------------------------------------------------
  function readCookie(name) {
    const prefix = name + '=';
    const parts = document.cookie ? document.cookie.split('; ') : [];
    for (const part of parts) {
      if (part.indexOf(prefix) === 0) {
        try {
          return decodeURIComponent(part.substring(prefix.length));
        } catch (e) {
          return part.substring(prefix.length);
        }
      }
    }
    return '';
  }

  function getCsrf() {
    if (state.csrf) return state.csrf;
    const cookie = readCookie(CSRF_COOKIE);
    if (cookie) return cookie;
    try {
      return window.sessionStorage.getItem(CSRF_STORAGE) || '';
    } catch (e) {
      return '';
    }
  }

  function setCsrf(token) {
    if (!token) return;
    state.csrf = token;
    try {
      window.sessionStorage.setItem(CSRF_STORAGE, token);
    } catch (e) {
      /* sessionStorage puede estar deshabilitado */
    }
  }

  // -----------------------------------------------------------------------
  // API
  // -----------------------------------------------------------------------
  /* Tienda que muestra esta página. El servidor rechaza la solicitud si la
     tienda activa ya es otra (por ejemplo, se cambió en otra pestaña). */
  function storeHeaders() {
    const user = state.user;
    if (!user || user.role === 'superadministrador' || !user.store_id) return {};
    return { 'X-Store-Id': String(user.store_id) };
  }

  async function request(path, options) {
    const opts = options || {};
    const method = (opts.method || 'GET').toUpperCase();
    const headers = Object.assign({ Accept: 'application/json' }, storeHeaders(), opts.headers || {});
    const fetchOptions = {
      method: method,
      credentials: 'same-origin',
      headers: headers,
    };

    if (opts.body !== undefined) {
      headers['Content-Type'] = 'application/json';
      fetchOptions.body = JSON.stringify(opts.body);
    }

    if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
      const token = getCsrf();
      if (token) headers['X-CSRF-Token'] = token;
    }

    const controller = new AbortController();
    const timeoutMs = opts.timeout || 20000;
    const timer = window.setTimeout(function () {
      controller.abort();
    }, timeoutMs);
    fetchOptions.signal = controller.signal;

    let response;
    try {
      response = await window.fetch(path, fetchOptions);
    } catch (error) {
      window.clearTimeout(timer);
      if (error && error.name === 'AbortError') {
        throw new ApiError('La solicitud tardó demasiado. Verifica tu conexión.', 0);
      }
      throw new ApiError('No se pudo conectar con el servidor. Revisa que Flask esté corriendo.', 0);
    }
    window.clearTimeout(timer);

    const contentType = response.headers.get('content-type') || '';
    let payload = null;
    if (contentType.indexOf('application/json') !== -1) {
      try {
        payload = await response.json();
      } catch (e) {
        payload = null;
      }
    } else {
      const text = (await response.text() || '').trim();
      if (response.status === 502 || response.status === 504) {
        payload = { message: 'El servidor tardó en responder (502 Bad Gateway). Por favor intenta de nuevo en unos momentos.' };
      } else if (response.status === 503) {
        payload = { message: 'Servicio en mantenimiento o no disponible (503). Intenta nuevamente.' };
      } else if (text.startsWith('<')) {
        payload = { message: 'Error en el servidor (' + response.status + '). Por favor intenta de nuevo.' };
      } else {
        payload = { message: text };
      }
    }

    if (!response.ok || (payload && payload.ok === false)) {
      const message =
        (payload && payload.message) ||
        (response.status === 401
          ? 'Tu sesión expiró.'
          : 'Ocurrió un error inesperado. Intenta de nuevo.');
      throw new ApiError(message, response.status, (payload && payload.errors) || {});
    }

    return payload ? payload.data : null;
  }

  /* Con la sesión vencida el servidor responde 401, o 403 si también venció la
     cookie CSRF. En los dos casos rechaza antes de guardar: se puede repetir. */
  function isSessionError(error) {
    return !!error && (error.status === 401 ||
      (error.status === 403 && /token de seguridad/i.test(error.message)));
  }

  /* Si la sesión vence, pide la contraseña encima de la página y repite la
     solicitud: así no se pierde el carrito ni lo escrito en un formulario.
     `background: true` es para consultas automáticas: fallan en silencio. */
  async function api(path, options) {
    try {
      return await request(path, options);
    } catch (error) {
      const automatic = options && options.background;
      if (!state.user || automatic || path.indexOf('/api/auth/') === 0 || !isSessionError(error)) throw error;
      if (!(await recoverSession())) throw error;
      return request(path, options);
    }
  }

  let recoverPromise = null;

  function recoverSession() {
    if (!recoverPromise) {
      recoverPromise = renewSession().finally(function () {
        recoverPromise = null;
      });
    }
    return recoverPromise;
  }

  async function renewSession() {
    let data = null;
    try {
      // Otra pestaña pudo haber iniciado sesión de nuevo.
      data = await request('/api/auth/me');
    } catch (error) {
      if (error.status !== 401) throw error;
    }
    const page = state.user;
    if (!data) {
      data = await askPassword(page);
      if (!data) return false;
      if (data.user.id === page.id && page.store_id && data.user.store_id !== page.store_id) {
        // Al entrar se vuelve a la tienda principal: se retoma la de la página.
        setCsrf(data.csrf_token);
        data = await request('/api/auth/switch-store', { method: 'POST', body: { store_id: page.store_id } });
      }
    }
    if (data.user.id !== page.id) {
      throw new ApiError('En este navegador entró otra cuenta. Recarga la página para continuar.', 409);
    }
    setCsrf(data.csrf_token);
    return true;
  }

  /* <dialog> propio y no SweetAlert: abrir otra alerta cerraría el formulario. */
  function askPassword(user) {
    const dialog = document.createElement('dialog');
    if (typeof dialog.showModal !== 'function') return Promise.resolve(null);
    dialog.setAttribute('aria-labelledby', 'relogin-title');
    dialog.style.cssText = 'width:min(420px,calc(100vw - 32px));margin:auto;padding:24px;border:0;border-radius:16px;' +
      'background:var(--surface);color:inherit;box-shadow:0 24px 60px rgba(0,0,0,.35)';
    dialog.innerHTML = [
      '<form class="stack">',
      '  <h2 id="relogin-title">Tu sesión venció</h2>',
      '  <p class="small muted">Escribe tu contraseña para seguir. Lo que llevas en esta página no se borra.</p>',
      '  <div class="form-group">',
      '    <label for="relogin-email">Correo</label>',
      '    <input type="email" id="relogin-email" autocomplete="username" readonly value="' + escapeHtml(user.email) + '">',
      '  </div>',
      '  <div class="form-group">',
      '    <label for="relogin-password">Contraseña</label>',
      '    <input type="password" id="relogin-password" autocomplete="current-password" maxlength="200" required>',
      '  </div>',
      '  <p class="small text-danger" role="alert" hidden></p>',
      '  <div class="row-between">',
      '    <button class="btn btn-ghost" type="button">Salir</button>',
      '    <button class="btn btn-primary" type="submit">Continuar</button>',
      '  </div>',
      '</form>',
    ].join('');
    document.body.appendChild(dialog);
    const password = dialog.querySelector('#relogin-password');
    const message = dialog.querySelector('[role="alert"]');
    const submit = dialog.querySelector('[type="submit"]');

    return new Promise(function (resolve) {
      function finish(data) {
        dialog.close();
        dialog.remove();
        resolve(data);
      }
      dialog.addEventListener('cancel', function (event) { event.preventDefault(); });
      // SweetAlert escucha el teclado en window y se llevaría el foco.
      dialog.addEventListener('keydown', function (event) { event.stopPropagation(); });
      dialog.querySelector('[type="button"]').addEventListener('click', function () {
        finish(null);
        state.user = null;
        window.location.replace('/login');
      });
      dialog.querySelector('form').addEventListener('submit', async function (event) {
        event.preventDefault();
        submit.disabled = true;
        message.hidden = true;
        try {
          finish(await request('/api/auth/login', {
            method: 'POST',
            body: { email: user.email, password: password.value },
          }));
        } catch (error) {
          message.textContent = error.message;
          message.hidden = false;
          submit.disabled = false;
          password.select();
        }
      });
      dialog.showModal();
      password.focus();
    });
  }

  // -----------------------------------------------------------------------
  // Sesión / shell
  // -----------------------------------------------------------------------
  function applySession(data) {
    state.user = data.user || null;
    state.permissions = Array.isArray(data.permissions) ? data.permissions : [];
    state.stores = Array.isArray(data.stores) ? data.stores : [];
    if (data.config) state.config = Object.assign(state.config, data.config);
    setCsrf(data.csrf_token);
    renderShell();
    renderStoreSwitcher();
    applyPermissions();
  }

  // -----------------------------------------------------------------------
  // Selector de tienda (administradores con varias tiendas)
  // -----------------------------------------------------------------------
  function renderStoreSwitcher() {
    const actions = document.querySelector('.topbar .topbar-actions');
    if (!actions || state.stores.length < 2 || document.getElementById('store-switcher')) return;
    const wrap = document.createElement('div');
    wrap.className = 'store-switcher';
    wrap.innerHTML =
      '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M4 10v10h16V10"/><path d="M3 10 5 4h14l2 6"/><path d="M9 20v-6h6v6"/></svg>' +
      '<select id="store-switcher" aria-label="Cambiar de tienda" title="Cambiar de tienda">' +
      state.stores.map(function (store) {
        return '<option value="' + store.id + '">' + escapeHtml(store.name) + '</option>';
      }).join('') +
      '</select>';
    actions.insertBefore(wrap, actions.firstChild);
    document.querySelector('.topbar').classList.add('has-store-switcher');

    const select = wrap.querySelector('select');
    select.value = String(state.user.store_id);
    select.addEventListener('change', function () {
      switchStore(Number(select.value), select);
    });

    window.addEventListener('storage', function (event) {
      if (event.key !== ACTIVE_STORE_STORAGE || !event.newValue) return;
      if (event.newValue.split(':')[0] === String(state.user.store_id)) return;
      fire({
        icon: 'info',
        title: 'Cambiaste de tienda en otra pestaña',
        text: 'Esta página todavía muestra ' + (state.user.store_name || 'la tienda anterior') + '. Recárgala para seguir trabajando.',
        confirmButtonText: 'Recargar',
        showCancelButton: true,
        cancelButtonText: 'Ahora no',
      }).then(function (result) {
        if (result && result.isConfirmed) window.location.reload();
      });
    });
  }

  async function switchStore(storeId, select) {
    const current = String(state.user.store_id);
    // Una página con trabajo sin guardar puede pedir confirmación.
    const check = new CustomEvent('monster:before-store-switch', { cancelable: true });
    if (!document.dispatchEvent(check)) {
      const confirmed = await confirmAction({
        title: '¿Cambiar de tienda?',
        text: 'Tienes una venta sin terminar. Si cambias de tienda se pierde.',
        confirmText: 'Sí, cambiar',
        cancelText: 'Seguir aquí',
      });
      if (!confirmed) {
        select.value = current;
        return;
      }
    }
    select.disabled = true;
    try {
      await api('/api/auth/switch-store', { method: 'POST', body: { store_id: storeId } });
    } catch (error) {
      select.disabled = false;
      select.value = current;
      await showError(error);
      return;
    }
    try {
      window.localStorage.setItem(ACTIVE_STORE_STORAGE, storeId + ':' + Date.now());
    } catch (e) {
      /* Sin localStorage las otras pestañas se enteran por el servidor. */
    }
    // Se vuelve a abrir la misma página, sin filtros de la tienda anterior.
    window.location.assign(window.location.pathname);
  }

  let shellPromise = null;

  async function initShell() {
    if (state.user) return state;
    if (shellPromise) return shellPromise;
    shellPromise = (async function () {
      let data;
      try {
        data = await api('/api/auth/me');
      } catch (error) {
        shellPromise = null;
        if (error.status === 401) {
          window.location.replace('/login');
          return null;
        }
        await showError(error);
        return null;
      }
      applySession(data);
      bindShell();
      return state;
    })();
    return shellPromise;
  }

  function bindShell() {
    if (state.shellReady) return;
    state.shellReady = true;

    const menuButton = document.getElementById('btn-menu');
    const overlay = document.getElementById('sidebar-overlay');
    const sidebar = document.getElementById('sidebar');
    const desktopQuery = window.matchMedia('(min-width: 900px)');

    function isDesktop() {
      return desktopQuery.matches;
    }

    function syncMenuButton() {
      if (!menuButton) return;
      const collapsed = isDesktop()
        ? document.body.classList.contains('sidebar-collapsed')
        : !sidebar || !sidebar.classList.contains('is-open');
      menuButton.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
      menuButton.setAttribute('aria-label', collapsed ? 'Mostrar menú' : 'Ocultar menú');
      if (sidebar) {
        if ('inert' in sidebar) sidebar.inert = collapsed;
        sidebar.setAttribute('aria-hidden', collapsed ? 'true' : 'false');
      }
    }

    // El fondo oscuro del cajón (celular) entra y sale con un fundido; se
    // oculta del todo cuando termina para no tapar la página.
    let overlayTimer = null;
    function showOverlay(show) {
      if (!overlay) return;
      window.clearTimeout(overlayTimer);
      if (show) {
        overlay.hidden = false;
        void overlay.offsetWidth;
        overlay.classList.add('is-visible');
        return;
      }
      overlay.classList.remove('is-visible');
      if (overlay.hidden) return;
      overlayTimer = window.setTimeout(function () {
        overlay.hidden = true;
      }, 300);
    }

    function setSidebar(open) {
      if (!sidebar) return;
      sidebar.classList.toggle('is-open', open);
      document.body.classList.toggle('nav-open', open && !isDesktop());
      showOverlay(open && !isDesktop());
      syncMenuButton();
    }

    function toggleDesktopSidebar() {
      const collapsed = !document.body.classList.contains('sidebar-collapsed');
      document.body.classList.toggle('sidebar-collapsed', collapsed);
      saveSidebarPreference(collapsed);
      document.body.classList.remove('nav-open');
      showOverlay(false);
      syncMenuButton();
    }

    if (menuButton) {
      menuButton.addEventListener('click', function () {
        // La animación del menú se activa con el primer clic: al cargar la
        // página el menú aparece ya en su sitio, sin deslizarse.
        document.documentElement.classList.add('nav-anim');
        if (isDesktop()) {
          toggleDesktopSidebar();
          return;
        }
        setSidebar(!sidebar.classList.contains('is-open'));
      });
    }
    if (overlay) {
      overlay.addEventListener('click', function () {
        setSidebar(false);
      });
    }
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && !isDesktop()) setSidebar(false);
    });
    window.addEventListener('resize', function () {
      if (isDesktop()) setSidebar(false);
      syncMenuButton();
    });
    document.querySelectorAll('#main-nav a').forEach(function (link) {
      link.addEventListener('click', function () {
        if (window.innerWidth < 900) setSidebar(false);
      });
    });
    syncMenuButton();

    const logoutButton = document.getElementById('btn-logout');
    if (logoutButton) {
      logoutButton.addEventListener('click', logout);
    }

    const alertsButton = document.getElementById('btn-alerts');
    if (alertsButton) {
      alertsButton.addEventListener('click', function () {
        if (typeof state.alertsHandler === 'function') {
          state.alertsHandler();
          return;
        }
        fire({
          icon: 'info',
          title: 'Alertas',
          text: 'No hay alertas pendientes por ahora.',
          confirmButtonText: 'Entendido',
        });
      });
    }
  }

  function renderShell() {
    const user = state.user;
    if (!user) return;

    const role = roleLabel(user.role);
    document.querySelectorAll('[data-field="user-name"]').forEach(function (el) {
      el.textContent = user.full_name || 'Usuario';
    });
    document.querySelectorAll('[data-field="user-role"]').forEach(function (el) {
      el.textContent = role;
    });
    document.querySelectorAll('[data-field="user-initials"]').forEach(function (el) {
      el.textContent = initials(user.full_name);
    });
    document.querySelectorAll('[data-field="store-name"]').forEach(function (el) {
      el.textContent = user.store_name || (user.role === 'superadministrador' ? 'Todas las tiendas' : 'Sin tienda');
    });
    document.querySelectorAll('[data-field="role-badge"]').forEach(function (el) {
      el.textContent = role;
      el.className = 'badge badge-role badge-' + user.role;
    });

    const first = (user.full_name || '').trim().split(/\s+/)[0] || '';
    document.querySelectorAll('[data-field="user-first-name"]').forEach(function (el) {
      el.textContent = first;
    });

    if (document.title.indexOf('MONSTER') === -1) {
      document.title = document.title + ' · MONSTER';
    }

    document.querySelectorAll('#main-nav a[data-route]').forEach(function (link) {
      const route = link.getAttribute('data-route');
      if (route && window.location.pathname === route) {
        link.classList.add('is-active');
        link.setAttribute('aria-current', 'page');
      }
    });
  }

  function applyPermissions() {
    const user = state.user;
    document.querySelectorAll('[data-permission]').forEach(function (el) {
      const permission = el.getAttribute('data-permission');
      const allowed = permission.split(',').map(function (item) {
        return item.trim();
      }).filter(Boolean);
      el.hidden = !allowed.some(can);
    });
    document.querySelectorAll('[data-super-only]').forEach(function (el) {
      el.hidden = !(user && user.role === 'superadministrador');
    });
    document.querySelectorAll('[data-admin-only]').forEach(function (el) {
      el.hidden = !(user && (user.role === 'superadministrador' || user.role === 'administrador'));
    });
    document.querySelectorAll('[data-store-picker]').forEach(function (el) {
      el.hidden = !(user && user.role === 'superadministrador');
    });
  }

  function isSuper() {
    return !!(state.user && state.user.role === 'superadministrador');
  }

  function isAdmin() {
    return !!(state.user && (state.user.role === 'superadministrador' || state.user.role === 'administrador'));
  }

  function currentStoreId() {
    if (!state.user) return null;
    if (!isSuper()) return state.user.store_id || null;
    return state.storeId || null;
  }

  /* Descarga un archivo del servidor con el nombre que este le da. */
  async function download(path, fallbackName) {
    loading('Generando archivo…');
    try {
      let response;
      try {
        response = await window.fetch(path, { credentials: 'same-origin', headers: storeHeaders() });
      } catch (error) {
        throw new ApiError('No se pudo conectar con el servidor. Revisa tu conexión.', 0);
      }
      if (!response.ok) {
        let message = 'No se pudo generar el archivo.';
        try {
          message = (await response.json()).message || message;
        } catch (error) {
          /* respuesta no JSON */
        }
        throw new ApiError(message, response.status);
      }
      const blob = await response.blob();
      const match = (response.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/);
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = match ? match[1] : fallbackName;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.setTimeout(function () { window.URL.revokeObjectURL(url); }, 2000);
      closeLoading();
      await toast('Archivo descargado.');
    } catch (error) {
      closeLoading();
      await showError(error);
    }
  }

  function setStoreId(value) {
    state.storeId = value ? Number(value) : null;
    try {
      if (state.storeId) window.sessionStorage.setItem('monster_store_id', String(state.storeId));
      else window.sessionStorage.removeItem('monster_store_id');
    } catch (e) {
      /* sessionStorage puede estar deshabilitado */
    }
    document.dispatchEvent(new CustomEvent('monster:store-changed', {
      detail: { storeId: state.storeId },
    }));
  }

  async function initStorePicker(selectId, onChange, settings) {
    const select = document.getElementById(selectId);
    const opts = settings || {};
    const allowAll = opts.allowAll !== false;
    if (!select) return currentStoreId();
    if (!isSuper()) {
      setStoreId(state.user.store_id || null);
      return state.storeId;
    }

    let saved = null;
    try {
      saved = window.sessionStorage.getItem('monster_store_id');
    } catch (e) {
      saved = null;
    }

    const stores = await api('/api/stores');
    const options = allowAll ? ['<option value="">Todas las tiendas</option>'] : [];
    stores.forEach(function (store) {
      const suffix = store.is_active ? '' : ' (inactiva)';
      options.push(
        '<option value="' + store.id + '">' +
          escapeHtml(store.name + ' · ' + store.code + suffix) +
        '</option>'
      );
    });
    select.innerHTML = options.join('');
    const hasSaved = saved && stores.some(function (store) {
      return String(store.id) === String(saved);
    });
    let initial = hasSaved ? String(saved) : '';
    if (!allowAll && !initial) {
      const firstActive = stores.filter(function (store) {
        return store.is_active;
      })[0] || stores[0];
      initial = firstActive ? String(firstActive.id) : '';
    }
    select.value = initial;
    setStoreId(select.value);
    syncSidebarStore(stores);

    select.addEventListener('change', function () {
      setStoreId(select.value);
      syncSidebarStore(stores);
      if (typeof onChange === 'function') onChange(state.storeId);
    });
    return state.storeId;
  }

  function syncSidebarStore(stores) {
    const current = stores.find(function (store) {
      return String(store.id) === String(state.storeId);
    });
    const label = state.storeId
      ? (current ? current.name : 'Tienda seleccionada')
      : 'Todas las tiendas';
    document.querySelectorAll('[data-field="store-name"]').forEach(function (node) {
      node.textContent = label;
    });
  }

  function withStoreQuery(path) {
    const storeId = currentStoreId();
    if (!storeId) return path;
    return path + (path.indexOf('?') === -1 ? '?' : '&') + 'store_id=' + encodeURIComponent(storeId);
  }

  function deviceStatusLabel(status) {
    const labels = {
      en_stock: 'En stock',
      apartado: 'Apartado',
      en_servicio: 'En servicio',
      prestado: 'Prestado',
      vendido: 'Vendido',
      sin_stock: 'Sin stock',
    };
    return labels[status] || status || '—';
  }

  function conditionLabel(condition) {
    const labels = { nuevo: 'Nuevo', exhibicion: 'Exhibición', recibido: 'Recibido' };
    return labels[condition] || condition || '—';
  }

  function movementLabel(type) {
    const labels = {
      entrada: 'Entrada',
      salida: 'Salida',
      ajuste: 'Ajuste',
      venta: 'Venta',
      compra: 'Compra',
      prestamo: 'Préstamo',
      devolucion: 'Devolución',
    };
    return labels[type] || type || '—';
  }

  function paymentLabel(method) {
    const labels = {
      efectivo: 'Efectivo',
      transferencia: 'Transferencia',
      tarjeta: 'Tarjeta',
      mixto: 'Mixto',
    };
    const key = String(method || '');
    const multiple = /^transferencia_(\d+)$/.exec(key);
    if (multiple) return 'Transferencia ' + Number(multiple[1]);
    return labels[key] || key || '—';
  }

  function controlTypeLabel(type) {
    const labels = { serializado: 'Serializado', por_cantidad: 'Por cantidad' };
    return labels[type] || type || '—';
  }

  function saleStatusLabel(status) {
    const labels = { completada: 'Completada', anulada: 'Anulada' };
    return labels[status] || status || '—';
  }

  function maintenanceStatusLabel(status) {
    const labels = { en_servicio: 'En servicio', devuelto: 'Devuelto', cancelado: 'Cancelado' };
    return labels[status] || status || '—';
  }

  function loanStatusLabel(status) {
    const labels = {
      pendiente_recepcion: 'Pendiente recepción',
      abierto: 'Abierto',
      pagado: 'Pagado',
      devuelto: 'Devuelto',
      vendido: 'Vendido',
      cancelado: 'Cancelado',
    };
    return labels[status] || status || '—';
  }

  function loanTypeLabel(type) {
    const labels = { entre_tiendas: 'Entre tiendas', persona: 'A persona' };
    return labels[type] || type || '—';
  }

  function alertStatusLabel(status) {
    const labels = {
      pendiente: 'Pendiente',
      contactado: 'Contactado',
      pospuesto: 'Pospuesto',
      resuelto: 'Resuelto',
    };
    return labels[status] || status || '—';
  }

  function alertTypeLabel(type) {
    const labels = { mantenimiento: 'Mantenimiento', prestamo: 'Préstamo' };
    return labels[type] || type || '—';
  }

  function eventLabel(type) {
    const labels = {
      entrada: 'Entrada',
      salida: 'Salida',
      ajuste: 'Ajuste',
      venta: 'Venta',
      compra: 'Compra',
      servicio: 'Envío a servicio',
      retorno: 'Retorno de servicio',
      contacto: 'Contacto',
      prestamo: 'Préstamo',
      recepcion: 'Recepción',
      devolucion: 'Devolución',
      cambio_estado: 'Cambio de estado',
      garantia: 'Garantía',
      otro: 'Otro',
    };
    return labels[type] || type || '—';
  }

  function can(permission) {
    if (!permission) return true;
    if (state.user && state.user.role === 'superadministrador') return true;
    if (Array.isArray(permission)) {
      return permission.some(function (item) {
        return can(item);
      });
    }
    if (typeof permission === 'string' && permission.indexOf(',') !== -1) {
      return permission.split(',').map(function (item) {
        return item.trim();
      }).some(function (item) {
        return can(item);
      });
    }
    return state.permissions.includes(permission);
  }

  async function guard(permission) {
    if (can(permission)) return true;
    await fire({
      icon: 'warning',
      title: 'Acceso restringido',
      text: 'Tu rol no tiene permiso para esta pantalla.',
      confirmButtonText: 'Volver al inicio',
    });
    window.location.replace('/home');
    return false;
  }

  async function logout() {
    const confirmed = await confirmAction({
      title: '¿Cerrar sesión?',
      text: 'Tendrás que ingresar de nuevo para continuar.',
      confirmText: 'Sí, salir',
      cancelText: 'Cancelar',
      icon: 'question',
    });
    if (!confirmed) return;
    try {
      await api('/api/auth/logout', { method: 'POST' });
    } catch (error) {
      /* La cookie se limpia igualmente al navegar al login */
    }
    try {
      window.sessionStorage.removeItem(CSRF_STORAGE);
    } catch (e) {
      /* noop */
    }
    state.loggedOut = true;
    window.location.replace('/login');
  }

  // -----------------------------------------------------------------------
  // UI helpers
  // -----------------------------------------------------------------------
  function fire(options) {
    if (window.Swal && typeof window.Swal.fire === 'function') {
      const shown = window.Swal.fire(options);
      if (!options || !(options.preConfirm || options.inputValidator)) return shown;
      state.openForm = shown;
      return shown.finally(function () {
        if (state.openForm === shown) state.openForm = null;
      });
    }
    if (options && options.text) window.alert(options.text);
    return Promise.resolve({ isConfirmed: true });
  }

  function hasOpenForm() {
    return !!state.openForm;
  }

  /* Si se cortó la conexión no se sabe si el servidor alcanzó a guardar. */
  function saveErrorMessage(error) {
    const message = (error && error.message) || 'Ocurrió un error inesperado.';
    return error && [0, 502, 504].includes(error.status)
      ? message + ' Antes de intentarlo otra vez, revisa si alcanzó a quedar guardado.'
      : message;
  }

  /* Formulario en ventana que guarda sin cerrarse. `submit(valor)` envía los
     datos; si falla, el error sale dentro de la ventana y lo escrito se
     conserva. La respuesta del servidor queda en `result.saved`. */
  function formFire(options, submit) {
    const validate = options.preConfirm;
    let saved;
    function idle() {
      return !window.Swal.isLoading();
    }
    return fire(Object.assign({}, options, {
      showLoaderOnConfirm: true,
      allowOutsideClick: idle,
      allowEscapeKey: idle,
      preConfirm: async function (input) {
        let value = input;
        if (validate) {
          const checked = await validate(input);
          if (checked === false) return false;
          if (checked !== undefined) value = checked;
        }
        try {
          saved = await submit(value);
        } catch (error) {
          window.Swal.showValidationMessage(escapeHtml(saveErrorMessage(error)));
          const box = window.Swal.getValidationMessage();
          if (box) box.scrollIntoView({ block: 'nearest' });
          return false;
        }
        return value;
      },
    })).then(function (result) {
      if (result) result.saved = saved;
      return result;
    });
  }

  /* Aviso suelto: una alerta de SweetAlert cerraría el formulario abierto. */
  function notice(message) {
    const node = document.createElement('div');
    node.setAttribute('role', 'status');
    node.textContent = message;
    node.style.cssText = 'position:fixed;z-index:1100;top:16px;right:16px;max-width:min(360px,calc(100vw - 32px));' +
      'padding:12px 16px;border-radius:12px;background:#18181a;color:#fff;box-shadow:0 12px 32px rgba(0,0,0,.3)';
    document.body.appendChild(node);
    window.setTimeout(function () { node.remove(); }, 5000);
    return Promise.resolve();
  }

  function toast(message, icon) {
    if (hasOpenForm()) return notice(message);
    if (window.Swal && typeof window.Swal.mixin === 'function') {
      const Toast = window.Swal.mixin({
        toast: true,
        position: 'top-end',
        showConfirmButton: false,
        timer: 2600,
        timerProgressBar: true,
        didOpen: function (el) {
          el.addEventListener('mouseenter', window.Swal.stopTimer);
          el.addEventListener('mouseleave', window.Swal.resumeTimer);
        },
      });
      return Toast.fire({ icon: icon || 'success', title: message });
    }
    return Promise.resolve();
  }

  function confirmAction(options) {
    const opts = options || {};
    return fire({
      title: opts.title || '¿Confirmas la acción?',
      text: opts.text || '',
      icon: opts.icon || 'warning',
      showCancelButton: true,
      confirmButtonText: opts.confirmText || 'Sí, continuar',
      cancelButtonText: opts.cancelText || 'Cancelar',
      reverseButtons: true,
      focusCancel: true,
    }).then(function (result) {
      return !!(result && result.isConfirmed);
    });
  }

  function loading(title) {
    if (window.Swal) {
      window.Swal.fire({
        title: title || 'Procesando…',
        allowOutsideClick: false,
        allowEscapeKey: false,
        didOpen: function () {
          window.Swal.showLoading();
        },
      });
    }
  }

  function closeLoading() {
    if (window.Swal) window.Swal.close();
  }

  async function showError(error) {
    if (error && error.status === 401) {
      let recovered = false;
      try {
        recovered = !!state.user && await recoverSession();
      } catch (failure) {
        return showError(failure);
      }
      if (!recovered) window.location.replace('/login');
      else toast('Sesión renovada. Intenta de nuevo.', 'info');
      return;
    }
    const message = (error && error.message) || 'Ocurrió un error inesperado.';
    if (hasOpenForm()) {
      await notice(message);
      return;
    }
    await fire({
      icon: 'error',
      title: 'No se pudo completar',
      text: message,
      confirmButtonText: 'Entendido',
    });
  }

  function formatMoney(value) {
    const number = Number(value || 0);
    try {
      return new Intl.NumberFormat('es-CO', {
        style: 'currency',
        currency: state.config.currency || 'COP',
        maximumFractionDigits: 0,
      }).format(Number.isFinite(number) ? number : 0);
    } catch (e) {
      return '$' + String(number);
    }
  }

  /* Regla del dinero escrito a mano (es-CO): el último separador manda y un
     grupo de exactamente tres dígitos después de él es de miles. Así "10.000",
     "10,000" y "10000" valen diez mil, mientras "10,50" y "10.50" valen diez
     con cincuenta. Devuelve NaN cuando no hay un número escribible. */
  function parseMoney(value) {
    if (typeof value === 'number') {
      return Number.isFinite(value) ? Math.round(value * 100) / 100 : NaN;
    }
    const text = String(value == null ? '' : value).replace(/[^\d.,]/g, '');
    if (!/\d/.test(text)) return NaN;
    const lastDot = text.lastIndexOf('.');
    const lastComma = text.lastIndexOf(',');
    if (lastDot !== -1 && lastComma !== -1) {
      const decimalAt = Math.max(lastDot, lastComma);
      const decimalChar = text.charAt(decimalAt);
      const cleaned = text
        .slice(0, decimalAt)
        .split(decimalChar === '.' ? ',' : '.')
        .join('') + '.' + text.slice(decimalAt + 1);
      return toAmount(cleaned);
    }
    const separator = lastDot !== -1 ? '.' : (lastComma !== -1 ? ',' : '');
    if (!separator) return toAmount(text);
    const groups = text.split(separator);
    const tail = groups[groups.length - 1];
    if (groups.length > 2 || tail.length === 3) {
      return toAmount(groups.join(''));
    }
    return toAmount(groups.join('.'));
  }

  function toAmount(text) {
    const number = Number(text);
    return Number.isFinite(number) ? Math.round(number * 100) / 100 : NaN;
  }

  /* Cómo se pinta un monto dentro de un campo editable. */
  function formatMoneyInput(value) {
    const number = Number(value || 0);
    if (!Number.isFinite(number)) return '0';
    try {
      return new Intl.NumberFormat('es-CO', {
        maximumFractionDigits: 2,
        useGrouping: true,
      }).format(number);
    } catch (e) {
      return String(number);
    }
  }

  function formatDateTime(value, dateOnly) {
    if (!value) return '—';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return '—';
    try {
      return new Intl.DateTimeFormat('es-CO', {
        dateStyle: 'medium',
        timeStyle: dateOnly ? undefined : 'short',
        timeZone: state.config.timezone || 'America/Bogota',
      }).format(date);
    } catch (e) {
      return date.toLocaleString('es-CO');
    }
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

  function roleLabel(role) {
    const labels = {
      superadministrador: 'Superadministrador',
      administrador: 'Administrador',
      vendedor: 'Vendedor',
    };
    return labels[role] || role || '—';
  }

  function initials(name) {
    const parts = String(name || '').trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return '?';
    return (parts[0].charAt(0) + (parts.length > 1 ? parts[1].charAt(0) : '')).toUpperCase();
  }

  function debounce(fn, wait) {
    let timer = null;
    return function () {
      const context = this;
      const args = arguments;
      window.clearTimeout(timer);
      timer = window.setTimeout(function () {
        fn.apply(context, args);
      }, wait || 300);
    };
  }

  function setAlertCount(count) {
    const badge = document.getElementById('alerts-badge');
    if (!badge) return;
    const total = Number(count) || 0;
    badge.textContent = total > 99 ? '99+' : String(total);
    badge.hidden = total <= 0;
  }

  function registerAlertsHandler(handler) {
    state.alertsHandler = typeof handler === 'function' ? handler : null;
  }

  // -----------------------------------------------------------------------
  // Lector de código de barras (emula teclado + Enter y soporte de cámara móvil)
  // -----------------------------------------------------------------------
  function openCameraScanner(callback, options) {
    if (window.CameraScanner && typeof window.CameraScanner.open === 'function') {
      return window.CameraScanner.open(callback, options);
    }
    return new Promise(function (resolve, reject) {
      const script = document.createElement('script');
      script.src = '/js/camera-scanner.js?v=20261105e';
      script.onload = function () {
        if (window.CameraScanner) {
          resolve(window.CameraScanner.open(callback, options));
        } else {
          reject(new Error('No se pudo inicializar el escáner de cámara.'));
        }
      };
      script.onerror = function () {
        reject(new Error('Error al cargar el módulo del escáner de cámara.'));
      };
      document.head.appendChild(script);
    });
  }

  function attachScanner(input, callback, options) {
    const element = typeof input === 'string' ? document.querySelector(input) : input;
    if (!element || typeof callback !== 'function') return null;
    const opts = options || {};
    element.addEventListener('keydown', function (event) {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      const value = element.value.trim();
      if (!value) return;
      callback(value);
      if (opts.clear !== false) element.value = '';
    });

    // Auto-vincular botón de cámara acompañante si existe en el contenedor
    const parent = element.closest('.input-with-cam, .scan-row, .form-group') || element.parentElement;
    if (parent) {
      const camBtn = parent.querySelector('.btn-cam-trigger, .scan-cam-btn, [data-action="scan-cam"]');
      if (camBtn && !camBtn._camBound) {
        camBtn._camBound = true;
        camBtn.addEventListener('click', function () {
          openCameraScanner(function (code) {
            if (opts.clear === false) {
              element.value = code;
            }
            callback(code);
          }, {
            targetInput: element,
            title: opts.title || 'Escanear código de barras'
          }).catch(function (err) {
            console.warn('Camera scan failed or cancelled:', err);
          });
        });
      }
    }

    return element;
  }

  function focusScanner(input) {
    const element = typeof input === 'string' ? document.querySelector(input) : input;
    if (element) {
      window.setTimeout(function () {
        element.focus();
      }, 80);
    }
  }

  window.App = {
    state: state,
    ApiError: ApiError,
    api: api,
    initShell: initShell,
    applySesion: applySession,
    can: can,
    guard: guard,
    logout: logout,
    fire: fire,
    formFire: formFire,
    hasOpenForm: hasOpenForm,
    saveErrorMessage: saveErrorMessage,
    toast: toast,
    confirm: confirmAction,
    loading: loading,
    closeLoading: closeLoading,
    showError: showError,
    formatMoney: formatMoney,
    parseMoney: parseMoney,
    formatMoneyInput: formatMoneyInput,
    formatDateTime: formatDateTime,
    escapeHtml: escapeHtml,
    roleLabel: roleLabel,
    initials: initials,
    debounce: debounce,
    setCsrf: setCsrf,
    getCsrf: getCsrf,
    storeHeaders: storeHeaders,
    isSuper: isSuper,
    isAdmin: isAdmin,
    currentStoreId: currentStoreId,
    setStoreId: setStoreId,
    download: download,
    initStorePicker: initStorePicker,
    withStoreQuery: withStoreQuery,
    deviceStatusLabel: deviceStatusLabel,
    conditionLabel: conditionLabel,
    movementLabel: movementLabel,
    paymentLabel: paymentLabel,
    controlTypeLabel: controlTypeLabel,
    saleStatusLabel: saleStatusLabel,
    maintenanceStatusLabel: maintenanceStatusLabel,
    loanStatusLabel: loanStatusLabel,
    loanTypeLabel: loanTypeLabel,
    alertStatusLabel: alertStatusLabel,
    alertTypeLabel: alertTypeLabel,
    eventLabel: eventLabel,
    setAlertCount: setAlertCount,
    registerAlertsHandler: registerAlertsHandler,
    attachScanner: attachScanner,
    focusScanner: focusScanner,
    openCameraScanner: openCameraScanner,
  };
})(window, document);
