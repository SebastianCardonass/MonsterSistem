/*
 * MONSTER - capa de interfaz del tema 2026.
 *
 * Este archivo no toca la lógica del backend ni el contrato de ids.
 * Solo agrupa la navegación existente, le pone iconos, añade la paleta de
 * comandos (Ctrl/Cmd + K) y la barra inferior del móvil.
 */
(function () {
  'use strict';

  var ROUTE_ICONS = {
    '/home': '<path d="M4 10.5 12 4l8 6.5"/><path d="M6 9.5V20h12V9.5"/><path d="M10 20v-5h4v5"/>',
    '/dashboard': '<path d="M4 13h6V4H4z"/><path d="M14 20h6v-9h-6z"/><path d="M4 20h6v-3H4z"/><path d="M14 7h6V4h-6z"/>',
    '/caja': '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5h8v2"/><path d="M3 12h18"/><path d="M12 12v3"/>',
    '/reportes': '<path d="M4 20V10"/><path d="M10 20V4"/><path d="M16 20v-7"/><path d="M22 20H2"/>',
    '/catalogo': '<path d="M4 5h7v14H4z"/><path d="M13 5h7v14h-7z"/><path d="M6.5 9h2"/><path d="M15.5 9h2"/>',
    '/inventario': '<path d="M3 8 12 3l9 5v8l-9 5-9-5z"/><path d="m3 8 9 5 9-5"/><path d="M12 13v8"/>',
    '/compras-usados': '<path d="M7 7h10l2 12H5z"/><path d="M9 7a3 3 0 0 1 6 0"/><path d="M9 13h6"/>',
    '/fotos-equipos': '<path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13.5" r="3.5"/>',
    '/proveedores': '<path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/><path d="M20 8v6M23 11h-6"/>',
    '/deudas': '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6"/><path d="M9 12h6"/><path d="M9 16h3"/>',
    '/ventas': '<path d="M3 6h18l-1.5 9h-15z"/><path d="M8 6V4h8v2"/><circle cx="9" cy="20" r="1.4"/><circle cx="17" cy="20" r="1.4"/>',
    '/ventas/historial': '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/><path d="M12 8v4l3 2"/>',
    '/apartados': '<path d="M6 3h12v18l-6-4-6 4z"/><path d="M9.5 8.5h5"/>',
    '/mantenimientos': '<path d="M14.5 6.5a4 4 0 0 0 5 5L11 20H4v-7z"/><path d="m14 4 6 6"/>',
    '/garantias': '<path d="M12 3 5 5.6v5.6c0 4.3 2.9 7.5 7 9.2 4.1-1.7 7-4.9 7-9.2V5.6z"/><path d="m9.2 12 2 2 3.6-3.8"/>',
    '/prestamos': '<path d="M4 8h7v8H4z"/><path d="M11 12h8"/><path d="m16 9 3 3-3 3"/>',
    '/tecnicos': '<circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><path d="M17 6h4v8"/>',
    '/etiquetas': '<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8" r="1.4"/>',
    '/dispositivos': '<rect x="6" y="3" width="12" height="18" rx="2.4"/><path d="M10.5 18h3"/>',
    '/tiendas': '<path d="M4 10v10h16V10"/><path d="M3 10 5 4h14l2 6"/><path d="M9 20v-6h6v6"/>',
    '/usuarios': '<circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><path d="M17 11v6"/><path d="M14 14h6"/>',
    '/configuracion': '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2 2 2 0 1 1-4 0 1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 3 15a2 2 0 1 1 0-4 1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 10 4.2a2 2 0 1 1 4 0 1.7 1.7 0 0 0 2.9 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 21 11a2 2 0 1 1 0 4z"/>',
  };

  var ICONS = {
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.4-3.4"/>',
    menu: '<path d="M4 7h16"/><path d="M4 12h16"/><path d="M4 17h16"/>',
    home: ROUTE_ICONS['/home'],
    sales: ROUTE_ICONS['/ventas'],
    inventory: ROUTE_ICONS['/inventario'],
    arrow: '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
  };

  var GROUPS = [
    { id: 'operacion', label: 'Operación', routes: ['/home', '/dashboard', '/caja', '/ventas', '/ventas/historial', '/apartados', '/reportes'] },
    { id: 'inventario', label: 'Inventario', routes: ['/catalogo', '/inventario', '/compras-usados', '/fotos-equipos', '/etiquetas', '/dispositivos'] },
    { id: 'servicio', label: 'Servicio', routes: ['/mantenimientos', '/garantias', '/tecnicos', '/prestamos'] },
    { id: 'administracion', label: 'Administración', routes: ['/proveedores', '/deudas', '/tiendas', '/usuarios', '/configuracion'] },
  ];

  var MOBILE_ITEMS = [
    { route: '/home', label: 'Inicio', icon: 'home' },
    { route: '/ventas', label: 'Ventas', icon: 'sales' },
    { route: '/inventario', label: 'Inventario', icon: 'inventory' },
  ];

  function svg(paths, className) {
    return '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"' +
      (className ? ' class="' + className + '"' : '') + '>' + paths + '</svg>';
  }

  function iconForRoute(route) {
    return ROUTE_ICONS[route] || '<circle cx="12" cy="12" r="8"/>';
  }

  function navLinks() {
    return Array.prototype.slice.call(document.querySelectorAll('#main-nav a[data-route]'));
  }

  function linkFor(route) {
    var links = navLinks();
    for (var i = 0; i < links.length; i += 1) {
      if (links[i].getAttribute('data-route') === route) return links[i];
    }
    return null;
  }

  // -------------------------------------------------------------------------
  // Navegación lateral: grupos e iconos
  // -------------------------------------------------------------------------
  function decorateLink(link) {
    var route = link.getAttribute('data-route') || '';
    if (!link.querySelector('.nav-label')) {
      var label = document.createElement('span');
      label.className = 'nav-label';
      while (link.firstChild) label.appendChild(link.firstChild);
      link.appendChild(label);
    }
    if (!link.querySelector('svg')) {
      link.insertAdjacentHTML('afterbegin', svg(iconForRoute(route)));
    }
  }

  function groupNavigation() {
    var nav = document.getElementById('main-nav');
    if (!nav || nav.getAttribute('data-grouped') === '1') return;
    nav.setAttribute('data-grouped', '1');

    var byRoute = {};
    navLinks().forEach(function (link) {
      byRoute[link.getAttribute('data-route')] = link;
      decorateLink(link);
    });

    GROUPS.forEach(function (group) {
      var section = document.createElement('div');
      section.className = 'nav-group';
      section.setAttribute('data-nav-group', group.id);

      var title = document.createElement('p');
      title.className = 'nav-group-label';
      title.textContent = group.label;
      section.appendChild(title);

      group.routes.forEach(function (route) {
        var link = byRoute[route];
        if (link) section.appendChild(link);
      });

      nav.appendChild(section);
    });

    // Cualquier enlace nuevo o no contemplado se queda al final, sin perderlo.
    var leftovers = navLinks().filter(function (link) {
      return !link.parentNode.classList.contains('nav-group');
    });
    if (leftovers.length) {
      var rest = document.createElement('div');
      rest.className = 'nav-group';
      rest.setAttribute('data-nav-group', 'otros');
      leftovers.forEach(function (link) { rest.appendChild(link); });
      nav.appendChild(rest);
    }

    syncGroupVisibility();
  }

  function syncGroupVisibility() {
    document.querySelectorAll('#main-nav .nav-group').forEach(function (group) {
      var links = group.querySelectorAll('a[data-route]');
      var visible = Array.prototype.some.call(links, function (link) {
        return !link.hidden;
      });
      if (group.hidden !== !visible) group.hidden = !visible;
    });
  }

  function watchNavigation() {
    var nav = document.getElementById('main-nav');
    if (!nav) return;
    var pending = false;
    var observer = new MutationObserver(function () {
      if (pending) return;
      pending = true;
      window.requestAnimationFrame(function () {
        pending = false;
        syncGroupVisibility();
        syncMobileNav();
      });
    });
    observer.observe(nav, { subtree: true, childList: true, attributes: true, attributeFilter: ['hidden'] });
  }

  // -------------------------------------------------------------------------
  // Buscador de la barra superior
  // -------------------------------------------------------------------------
  function addSearchButton() {
    var actions = document.querySelector('.topbar .topbar-actions');
    if (!actions || document.getElementById('btn-command')) return;
    var button = document.createElement('button');
    button.type = 'button';
    button.id = 'btn-command';
    button.className = 'topbar-search';
    button.setAttribute('aria-label', 'Buscar en Monster (Ctrl + K)');
    button.innerHTML = svg(ICONS.search) +
      '<span class="topbar-search-label">Buscar</span>' +
      '<span class="topbar-kbd" aria-hidden="true">Ctrl K</span>';
    button.addEventListener('click', openPalette);
    actions.insertBefore(button, actions.firstChild);
  }

  // -------------------------------------------------------------------------
  // Paleta de comandos
  // -------------------------------------------------------------------------
  var palette = null;
  var paletteInput = null;
  var paletteList = null;
  var paletteItems = [];
  var paletteIndex = 0;
  var lastFocused = null;

  function normalize(value) {
    return String(value || '')
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '');
  }

  function paletteEntries() {
    var entries = [];
    document.querySelectorAll('#main-nav .nav-group').forEach(function (group) {
      if (group.hidden) return;
      var label = group.querySelector('.nav-group-label');
      group.querySelectorAll('a[data-route]').forEach(function (link) {
        if (link.hidden) return;
        var text = link.querySelector('.nav-label');
        entries.push({
          route: link.getAttribute('data-route'),
          label: (text ? text.textContent : link.textContent).trim(),
          group: label ? label.textContent.trim() : 'Ir a',
        });
      });
    });
    return entries;
  }

  function buildPalette() {
    if (palette) return palette;
    var host = document.createElement('div');
    host.className = 'cmdk';
    host.id = 'cmdk';
    host.setAttribute('role', 'dialog');
    host.setAttribute('aria-modal', 'true');
    host.setAttribute('aria-label', 'Buscar en Monster');
    host.hidden = true;
    host.innerHTML =
      '<div class="cmdk-backdrop" data-cmdk-close></div>' +
      '<div class="cmdk-panel" role="document">' +
        '<div class="cmdk-field">' +
          svg(ICONS.search) +
          '<input class="cmdk-input" id="cmdk-input" type="text" role="combobox" ' +
            'aria-expanded="true" aria-controls="cmdk-list" aria-autocomplete="list" ' +
            'autocomplete="off" spellcheck="false" placeholder="Buscar una página…">' +
          '<kbd class="cmdk-kbd">Esc</kbd>' +
        '</div>' +
        '<ul class="cmdk-list" id="cmdk-list" role="listbox" aria-label="Páginas"></ul>' +
        '<div class="cmdk-foot">' +
          '<span><kbd>↑</kbd><kbd>↓</kbd> moverse</span>' +
          '<span><kbd>Enter</kbd> abrir</span>' +
          '<span><kbd>Esc</kbd> cerrar</span>' +
        '</div>' +
      '</div>';
    document.body.appendChild(host);

    palette = host;
    paletteInput = host.querySelector('.cmdk-input');
    paletteList = host.querySelector('.cmdk-list');

    host.addEventListener('click', function (event) {
      if (event.target.closest('[data-cmdk-close]')) closePalette();
    });

    paletteInput.addEventListener('input', renderPalette);
    paletteInput.addEventListener('keydown', onPaletteKeydown);
    paletteList.addEventListener('mousemove', function (event) {
      var item = event.target.closest('.cmdk-item');
      if (!item) return;
      setPaletteIndex(Number(item.getAttribute('data-index')) || 0, false);
    });

    return palette;
  }

  function renderPalette() {
    var query = normalize(paletteInput.value.trim());
    var entries = paletteEntries();
    if (query) {
      entries = entries.filter(function (entry) {
        return (' ' + normalize(entry.label)).indexOf(' ' + query) !== -1;
      });
    }

    paletteItems = entries;
    paletteIndex = 0;
    paletteList.innerHTML = '';

    if (!entries.length) {
      var empty = document.createElement('li');
      empty.className = 'cmdk-empty';
      empty.textContent = 'No encontramos esa página. Prueba con «ventas» o «inventario».';
      paletteList.appendChild(empty);
      paletteInput.removeAttribute('aria-activedescendant');
      return;
    }

    entries.forEach(function (entry, index) {
      var item = document.createElement('li');
      item.innerHTML =
        '<button type="button" class="cmdk-item" role="option" id="cmdk-item-' + index + '" ' +
          'data-index="' + index + '" aria-selected="' + (index === 0) + '">' +
          svg(iconForRoute(entry.route)) +
          '<span class="cmdk-item-label">' + entry.label + '</span>' +
          '<span class="cmdk-item-group">' + entry.group + '</span>' +
        '</button>';
      item.querySelector('button').addEventListener('click', function () {
        goTo(entry.route);
      });
      paletteList.appendChild(item);
    });

    setPaletteIndex(0, false);
    paletteInput.setAttribute('aria-activedescendant', 'cmdk-item-0');
  }

  function setPaletteIndex(index, scroll) {
    if (!paletteItems.length) return;
    paletteIndex = (index + paletteItems.length) % paletteItems.length;
    var buttons = paletteList.querySelectorAll('.cmdk-item');
    Array.prototype.forEach.call(buttons, function (button, i) {
      var active = i === paletteIndex;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
      if (active && scroll !== false) {
        button.scrollIntoView({ block: 'nearest' });
      }
    });
    paletteInput.setAttribute('aria-activedescendant', 'cmdk-item-' + paletteIndex);
  }

  function onPaletteKeydown(event) {
    if (event.key === 'Escape') {
      event.preventDefault();
      closePalette();
      return;
    }
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setPaletteIndex(paletteIndex + 1);
      return;
    }
    if (event.key === 'ArrowUp') {
      event.preventDefault();
      setPaletteIndex(paletteIndex - 1);
      return;
    }
    if (event.key === 'Home') {
      event.preventDefault();
      setPaletteIndex(0);
      return;
    }
    if (event.key === 'End') {
      event.preventDefault();
      setPaletteIndex(paletteItems.length - 1);
      return;
    }
    if (event.key === 'Enter') {
      event.preventDefault();
      var entry = paletteItems[paletteIndex];
      if (entry) goTo(entry.route);
    }
  }

  function goTo(route) {
    closePalette();
    window.location.assign(route);
  }

  function openPalette() {
    buildPalette();
    lastFocused = document.activeElement;
    palette.hidden = false;
    document.body.classList.add('cmdk-open');
    paletteInput.value = '';
    renderPalette();
    window.requestAnimationFrame(function () { paletteInput.focus(); });
  }

  function closePalette() {
    if (!palette || palette.hidden) return;
    palette.hidden = true;
    document.body.classList.remove('cmdk-open');
    if (lastFocused && typeof lastFocused.focus === 'function') {
      lastFocused.focus();
    }
  }

  function bindPaletteShortcuts() {
    document.addEventListener('keydown', function (event) {
      var target = event.target;
      var typing = target && (
        target.tagName === 'INPUT' ||
        target.tagName === 'TEXTAREA' ||
        target.tagName === 'SELECT' ||
        target.isContentEditable
      );

      if ((event.ctrlKey || event.metaKey) && normalize(event.key) === 'k') {
        event.preventDefault();
        if (palette && !palette.hidden) closePalette();
        else openPalette();
        return;
      }

      if (event.key === '/' && !typing && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        openPalette();
      }
    });
  }

  // -------------------------------------------------------------------------
  // Barra inferior (móvil)
  // -------------------------------------------------------------------------
  function currentRoute() {
    return window.location.pathname.replace(/\/+$/, '') || '/';
  }

  function routeIsActive(route) {
    var current = currentRoute();
    if (route === '/home') return current === '/home';
    return current === route || current.indexOf(route + '/') === 0;
  }

  function buildMobileNav() {
    if (document.querySelector('.mobile-nav')) return;
    var nav = document.createElement('nav');
    nav.className = 'mobile-nav';
    nav.setAttribute('aria-label', 'Accesos rápidos');

    MOBILE_ITEMS.forEach(function (item) {
      var link = document.createElement('a');
      link.className = 'mobile-nav-item';
      link.href = item.route;
      link.setAttribute('data-mobile-route', item.route);
      link.innerHTML = svg(ICONS[item.icon]) + '<span>' + item.label + '</span>';
      nav.appendChild(link);
    });

    var menu = document.createElement('button');
    menu.type = 'button';
    menu.className = 'mobile-nav-item';
    menu.setAttribute('data-mobile-menu', '');
    menu.setAttribute('aria-label', 'Abrir el menú');
    menu.innerHTML = svg(ICONS.menu) + '<span>Menú</span>';
    menu.addEventListener('click', function () {
      var button = document.getElementById('btn-menu');
      if (button) button.click();
    });
    nav.appendChild(menu);

    document.body.appendChild(nav);
    document.body.classList.add('has-mobile-nav');
    syncMobileNav();
    observeSidebarState(menu);
  }

  function syncMobileNav() {
    document.querySelectorAll('.mobile-nav-item[data-mobile-route]').forEach(function (link) {
      var route = link.getAttribute('data-mobile-route');
      var navLink = linkFor(route);
      var hidden = navLink ? navLink.hidden : false;
      var active = !hidden && routeIsActive(route);
      if (link.hidden !== hidden) link.hidden = hidden;
      link.classList.toggle('is-active', active);
      if (active) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
  }

  function observeSidebarState(menuButton) {
    var body = document.body;
    var observer = new MutationObserver(function () {
      var open = body.classList.contains('nav-open');
      menuButton.classList.toggle('is-active', open);
      menuButton.setAttribute('aria-label', open ? 'Cerrar el menú' : 'Abrir el menú');
    });
    observer.observe(body, { attributes: true, attributeFilter: ['class'] });
  }

  // -------------------------------------------------------------------------
  // Detalles de la barra superior
  // -------------------------------------------------------------------------
  function bindTopbarShadow() {
    var topbar = document.querySelector('.topbar');
    if (!topbar) return;
    function sync() {
      topbar.classList.toggle('is-scrolled', window.scrollY > 6);
    }
    window.addEventListener('scroll', sync, { passive: true });
    sync();
  }

  // -------------------------------------------------------------------------
  // Contador de equipos sin fotos junto al enlace del menú
  // -------------------------------------------------------------------------
  function setPhotosCount(count) {
    var link = linkFor('/fotos-equipos');
    if (!link) return;
    var badge = link.querySelector('.nav-count');
    if (!count) {
      if (badge) badge.remove();
      return;
    }
    if (!badge) {
      badge = document.createElement('span');
      badge.className = 'nav-count';
      link.appendChild(badge);
    }
    badge.textContent = count > 99 ? '99+' : String(count);
    badge.setAttribute('aria-label', count + ' equipos sin fotos');
  }

  function loadPhotosCount() {
    var App = window.App;
    if (!App || typeof App.initShell !== 'function') return;
    document.addEventListener('monster:photos-pending', function (event) {
      setPhotosCount(Number(event.detail) || 0);
    });
    App.initShell().then(function (session) {
      if (!session) return;
      var allowed = ['inventory', 'inventory_view', 'purchases_used'].some(App.can);
      if (!allowed) return;
      return App.api('/api/device-photos/pending-count', { background: true }).then(function (data) {
        setPhotosCount((data && data.pending_count) || 0);
      });
    }).catch(function () { /* el contador es opcional */ });
  }

  function init() {
    groupNavigation();
    loadPhotosCount();
    addSearchButton();
    buildMobileNav();
    watchNavigation();
    bindPaletteShortcuts();
    bindTopbarShadow();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
