/* Vitrina pública: equipos en stock con fotos, precio y características. Sin sesión. */
(function (window, document) {
  'use strict';

  const CONDITIONS = { nuevo: 'Nuevo', exhibicion: 'Exhibición', recibido: 'Usado' };
  const SIM = { fisica: 'SIM física', digital: 'eSIM' };

  const state = {
    token: '',
    store: null,
    devices: [],
    category: '',
    viewer: { device: null, index: 0 },
  };

  function el(id) {
    return document.getElementById(id);
  }

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function money(value) {
    return '$ ' + Math.round(Number(value) || 0).toLocaleString('es-CO');
  }

  function deviceName(device) {
    return [device.brand, device.model].filter(Boolean).join(' ');
  }

  function api(path) {
    return '/api/vitrina/public/' + encodeURIComponent(state.token) + path;
  }

  function specs(device) {
    const list = [];
    if (device.condition) {
      list.push({
        text: CONDITIONS[device.condition] || device.condition,
        cls: device.condition === 'nuevo' ? 'is-new' : (device.condition === 'recibido' ? 'is-used' : ''),
      });
    }
    const storage = device.storage_gb || device.memory_gb;
    if (storage) list.push({ text: storage >= 1024 && storage % 1024 === 0 ? (storage / 1024) + ' TB' : storage + ' GB' });
    if (device.ram_gb) list.push({ text: device.ram_gb + ' GB RAM' });
    if (device.color) list.push({ text: device.color });
    if (device.battery_percent != null) list.push({ text: 'Batería ' + device.battery_percent + '%' });
    if (device.sim_type) list.push({ text: SIM[device.sim_type] || device.sim_type });
    if (device.screen_inches) list.push({ text: String(device.screen_inches).replace('.', ',') + '"' });
    if (device.processor) list.push({ text: device.processor });
    return list;
  }

  function whatsappNumber() {
    const phone = state.store && state.store.phone;
    if (!phone) return '';
    let digits = String(phone).replace(/\D/g, '');
    if (digits.length === 10) digits = '57' + digits;
    return digits.length >= 11 ? digits : '';
  }

  function whatsappLink(message) {
    const number = whatsappNumber();
    if (!number) return '';
    return 'https://wa.me/' + number + '?text=' + encodeURIComponent(message);
  }

  // -------------------------------------------------------------------------
  // Render
  // -------------------------------------------------------------------------
  function filtered() {
    const term = el('vt-search').value.trim().toLowerCase();
    const sort = el('vt-sort').value;
    const list = state.devices.filter(function (device) {
      if (state.category && device.category !== state.category) return false;
      if (!term) return true;
      return (deviceName(device) + ' ' + (device.color || '') + ' ' + (device.category || ''))
        .toLowerCase().indexOf(term) !== -1;
    });
    if (sort === 'price-asc') list.sort(function (a, b) { return a.sale_price - b.sale_price; });
    if (sort === 'price-desc') list.sort(function (a, b) { return b.sale_price - a.sale_price; });
    return list;
  }

  function cardHtml(device) {
    const name = deviceName(device);
    const photos = device.photos.map(function (photo, index) {
      return '<button class="vt-photo" type="button" data-open="' + device.id + '" data-index="' + index + '" aria-label="Ver foto ' + (index + 1) + ' de ' + esc(name) + '">' +
        '<img src="' + esc(photo.url) + '" alt="' + esc(name) + ', foto ' + (index + 1) + '"' + (index ? ' loading="lazy"' : '') + ' decoding="async">' +
      '</button>';
    }).join('');
    const chips = specs(device).map(function (spec) {
      return '<li' + (spec.cls ? ' class="' + spec.cls + '"' : '') + '>' + esc(spec.text) + '</li>';
    }).join('');
    const wa = whatsappLink('Hola, me interesa el ' + name + (device.color ? ' ' + device.color : '') + ' de ' + money(device.sale_price) + '. ¿Sigue disponible?');
    const ask = wa
      ? '<a class="vt-btn vt-btn-wa" href="' + esc(wa) + '" target="_blank" rel="noopener">Preguntar</a>'
      : '<button class="vt-btn" type="button" data-open="' + device.id + '" data-index="0">Ver fotos</button>';
    return (
      '<article class="vt-card">' +
        '<div class="vt-photos">' + photos +
          (device.photos.length > 1 ? '<span class="vt-photo-count">' + device.photos.length + ' fotos</span>' : '') +
        '</div>' +
        '<div class="vt-body">' +
          '<h2 class="vt-title">' + esc(name) + '</h2>' +
          '<div class="vt-price">' + esc(money(device.sale_price)) + '</div>' +
          (chips ? '<ul class="vt-specs">' + chips + '</ul>' : '') +
          '<div class="vt-actions">' +
            '<a class="vt-btn" href="' + esc(api('/devices/' + device.id + '/photos.zip')) + '" download aria-label="Descargar las fotos de ' + esc(name) + '">Descargar</a>' +
            ask +
          '</div>' +
        '</div>' +
      '</article>'
    );
  }

  function render() {
    const list = filtered();
    el('vt-grid').innerHTML = list.map(cardHtml).join('');
    const empty = el('vt-empty');
    empty.hidden = list.length > 0;
    if (!list.length) {
      empty.textContent = state.devices.length
        ? 'Ningún equipo coincide con la búsqueda.'
        : 'En este momento no hay equipos publicados. Vuelve a consultar más tarde.';
    }
  }

  function renderCategories() {
    const names = Array.from(new Set(state.devices.map(function (d) { return d.category; }).filter(Boolean))).sort();
    const host = el('vt-categories');
    if (names.length < 2) {
      host.hidden = true;
      return;
    }
    host.innerHTML = ['Todos'].concat(names).map(function (name, index) {
      const value = index ? name : '';
      return '<button class="vt-chip" type="button" data-category="' + esc(value) + '" aria-pressed="' + (value === state.category) + '">' + esc(name) + '</button>';
    }).join('');
  }

  // -------------------------------------------------------------------------
  // Visor de fotos
  // -------------------------------------------------------------------------
  function showPhoto() {
    const device = state.viewer.device;
    const photo = device.photos[state.viewer.index];
    const img = el('vt-viewer-img');
    img.src = photo.url;
    img.alt = deviceName(device) + ', foto ' + (state.viewer.index + 1);
    el('vt-viewer-title').textContent = deviceName(device);
    el('vt-viewer-count').textContent = (state.viewer.index + 1) + ' / ' + device.photos.length;
    el('vt-download-one').href = api('/photos/' + photo.id);
    el('vt-download-all').href = api('/devices/' + device.id + '/photos.zip');
    const many = device.photos.length > 1;
    el('vt-viewer-prev').hidden = !many;
    el('vt-viewer-next').hidden = !many;
  }

  function openViewer(deviceId, index) {
    const device = state.devices.find(function (d) { return String(d.id) === String(deviceId); });
    if (!device) return;
    state.viewer = { device: device, index: Number(index) || 0 };
    showPhoto();
    el('vt-viewer').hidden = false;
    document.body.style.overflow = 'hidden';
    el('vt-viewer-close').focus();
  }

  function closeViewer() {
    el('vt-viewer').hidden = true;
    document.body.style.overflow = '';
  }

  function step(delta) {
    const total = state.viewer.device.photos.length;
    state.viewer.index = (state.viewer.index + delta + total) % total;
    showPhoto();
  }

  // -------------------------------------------------------------------------
  // Arranque
  // -------------------------------------------------------------------------
  function bind() {
    el('vt-search').addEventListener('input', render);
    el('vt-sort').addEventListener('change', render);
    el('vt-categories').addEventListener('click', function (event) {
      const chip = event.target.closest('[data-category]');
      if (!chip) return;
      state.category = chip.getAttribute('data-category');
      renderCategories();
      render();
    });
    el('vt-grid').addEventListener('click', function (event) {
      const opener = event.target.closest('[data-open]');
      if (opener) openViewer(opener.getAttribute('data-open'), opener.getAttribute('data-index'));
    });
    el('vt-viewer-close').addEventListener('click', closeViewer);
    el('vt-viewer-prev').addEventListener('click', function () { step(-1); });
    el('vt-viewer-next').addEventListener('click', function () { step(1); });
    document.addEventListener('keydown', function (event) {
      if (el('vt-viewer').hidden) return;
      if (event.key === 'Escape') closeViewer();
      if (event.key === 'ArrowLeft') step(-1);
      if (event.key === 'ArrowRight') step(1);
    });
    let startX = null;
    el('vt-viewer-img').addEventListener('touchstart', function (event) {
      startX = event.touches[0].clientX;
    }, { passive: true });
    el('vt-viewer-img').addEventListener('touchend', function (event) {
      if (startX == null) return;
      const dx = event.changedTouches[0].clientX - startX;
      if (Math.abs(dx) > 40 && state.viewer.device.photos.length > 1) step(dx < 0 ? 1 : -1);
      startX = null;
    });
  }

  async function boot() {
    const parts = window.location.pathname.split('/').filter(Boolean);
    state.token = parts[0] === 'vitrina' ? (parts[1] || '') : '';
    bind();
    let payload = null;
    try {
      const response = await window.fetch(api(''), { headers: { Accept: 'application/json' }, credentials: 'omit' });
      payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.message || 'No disponible');
    } catch (error) {
      el('vt-summary').textContent = (payload && payload.message) || 'Este enlace no existe o ya no está disponible.';
      return;
    }
    const data = payload.data;
    state.store = data.store;
    state.devices = data.devices || [];
    el('vt-store-name').textContent = data.store.name;
    document.title = 'Equipos disponibles · ' + data.store.name;
    const meta = [data.store.address, data.store.phone].filter(Boolean).join(' · ');
    el('vt-store-meta').textContent = meta || 'Equipos disponibles';
    const wa = whatsappLink('Hola, vi los equipos disponibles de ' + data.store.name + '.');
    if (wa) {
      el('vt-whatsapp').href = wa;
      el('vt-whatsapp').hidden = false;
    }
    const count = state.devices.length;
    el('vt-summary').textContent = count
      ? count + (count === 1 ? ' equipo disponible' : ' equipos disponibles') + ' en ' + data.store.name + '. Toca una foto para verla en grande y descargarla.'
      : 'Equipos disponibles en ' + data.store.name + '.';
    el('vt-filters').hidden = count === 0;
    renderCategories();
    render();
  }

  document.addEventListener('DOMContentLoaded', function () {
    boot();
  });
})(window, document);
