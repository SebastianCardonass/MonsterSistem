/* ==========================================================================
   MONSTER · Temas de color

   Se carga sin defer en el <head> para aplicar el tema antes de pintar
   (sin parpadeo). Después pone el botón «Tema» en la barra superior.
   El tema se guarda en este navegador (localStorage), no en el servidor.
   ========================================================================== */
(function () {
  'use strict';

  var STORAGE_KEY = 'monster-theme';
  var THEMES = [
    { id: 'monster', label: 'Monster', hint: 'Rojo, barra negra', swatch: '#d91f2f', bar: '#0a0a0b' },
    { id: 'verde', label: 'Verde', hint: 'Menú verde bosque', swatch: '#15803d', bar: '#ffffff' },
    { id: 'rosado', label: 'Rosado', hint: 'Suave y redondeado', swatch: '#d6246e', bar: '#fff7fa' },
    { id: 'amarillo', label: 'Amarillo', hint: 'Negro y amarillo', swatch: '#f5e400', bar: '#0a0a0b' },
    { id: 'gris', label: 'Gris formal', hint: 'Pizarra, esquinas rectas', swatch: '#374151', bar: '#1f2937' },
    { id: 'oscuro', label: 'Oscuro', hint: 'Fondo negro', swatch: '#18181a', bar: '#18181a' }
  ];

  function find(id) {
    for (var i = 0; i < THEMES.length; i += 1) {
      if (THEMES[i].id === id) return THEMES[i];
    }
    return THEMES[0];
  }

  function stored() {
    try {
      return localStorage.getItem(STORAGE_KEY) || 'monster';
    } catch (error) {
      return 'monster';
    }
  }

  function apply(id) {
    var theme = find(id);
    var root = document.documentElement;
    if (theme.id === 'monster') {
      root.removeAttribute('data-theme');
    } else {
      root.setAttribute('data-theme', theme.id);
    }
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', theme.bar);
    return theme;
  }

  function save(id) {
    try {
      localStorage.setItem(STORAGE_KEY, id);
    } catch (error) {
      /* Modo privado: el tema dura hasta cerrar la pestaña. */
    }
  }

  // 1. Antes de pintar.
  apply(stored());

  // 2. Botón y menú en la barra superior.
  var ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="13.5" cy="6.5" r="1.2"/><circle cx="17.5" cy="10.5" r="1.2"/><circle cx="8.5" cy="7.5" r="1.2"/><circle cx="6.5" cy="12.5" r="1.2"/><path d="M12 2a10 10 0 0 0 0 20c1.1 0 2-.9 2-2 0-.5-.2-1-.5-1.3-.3-.4-.5-.8-.5-1.3 0-1.1.9-2 2-2h2.4A5.6 5.6 0 0 0 22 9.8C22 5.5 17.5 2 12 2z"/></svg>';

  function buildPicker() {
    var actions = document.querySelector('.topbar-actions');
    if (!actions || document.getElementById('btn-theme')) return;

    var wrap = document.createElement('div');
    wrap.className = 'theme-picker';

    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'icon-btn';
    button.id = 'btn-theme';
    button.setAttribute('aria-label', 'Cambiar tema de color');
    button.setAttribute('aria-haspopup', 'true');
    button.setAttribute('aria-expanded', 'false');
    button.setAttribute('aria-controls', 'theme-menu');
    button.title = 'Tema';
    button.innerHTML = ICON;

    var menu = document.createElement('div');
    menu.className = 'theme-menu';
    menu.id = 'theme-menu';
    menu.setAttribute('role', 'radiogroup');
    menu.setAttribute('aria-label', 'Tema de color');
    menu.hidden = true;

    var title = document.createElement('p');
    title.className = 'theme-menu-title';
    title.textContent = 'Tema';
    menu.appendChild(title);

    THEMES.forEach(function (theme) {
      var option = document.createElement('button');
      option.type = 'button';
      option.className = 'theme-option';
      option.setAttribute('role', 'radio');
      option.setAttribute('data-theme-option', theme.id);
      option.innerHTML =
        '<span class="theme-swatch" style="--swatch:' + theme.swatch + '" aria-hidden="true"></span>' +
        '<span class="theme-option-body"><strong>' + theme.label + '</strong><small>' + theme.hint + '</small></span>' +
        '<svg class="theme-check" viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 5 5 9-10"/></svg>';
      option.addEventListener('click', function () {
        save(theme.id);
        apply(theme.id);
        sync();
        close();
        button.focus();
      });
      menu.appendChild(option);
    });

    function sync() {
      var current = stored();
      menu.querySelectorAll('.theme-option').forEach(function (option) {
        var on = option.getAttribute('data-theme-option') === current;
        option.setAttribute('aria-checked', on ? 'true' : 'false');
        option.classList.toggle('is-active', on);
      });
    }

    function open() {
      sync();
      menu.hidden = false;
      button.setAttribute('aria-expanded', 'true');
      var active = menu.querySelector('.theme-option.is-active') || menu.querySelector('.theme-option');
      if (active) active.focus();
    }

    function close() {
      menu.hidden = true;
      button.setAttribute('aria-expanded', 'false');
    }

    button.addEventListener('click', function (event) {
      event.stopPropagation();
      if (menu.hidden) open(); else close();
    });

    menu.addEventListener('keydown', function (event) {
      var items = Array.prototype.slice.call(menu.querySelectorAll('.theme-option'));
      var index = items.indexOf(document.activeElement);
      if (event.key === 'Escape') {
        close();
        button.focus();
      } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        var next = event.key === 'ArrowDown' ? index + 1 : index - 1;
        items[(next + items.length) % items.length].focus();
      }
    });

    document.addEventListener('click', function (event) {
      if (!menu.hidden && !wrap.contains(event.target)) close();
    });

    wrap.appendChild(button);
    wrap.appendChild(menu);

    var anchor = actions.querySelector('.user-chip') || actions.querySelector('#btn-logout');
    actions.insertBefore(wrap, anchor);
  }

  // Otra pestaña cambió el tema: se sigue.
  window.addEventListener('storage', function (event) {
    if (event.key === STORAGE_KEY) apply(event.newValue || 'monster');
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', buildPicker);
  } else {
    buildPicker();
  }

  window.MonsterTheme = { apply: apply, list: THEMES };
})();
