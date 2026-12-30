/* Fotos de equipos: lista de pendientes y subida desde el celular */
(function (window, document) {
  'use strict';

  const App = window.App;
  const MAX_SIDE = 1600;
  const JPEG_QUALITY = 0.82;
  const PERMISSIONS = ['inventory', 'inventory_view', 'purchases_used'];

  const local = {
    tab: 'pendientes',
    minPhotos: 2,
    device: null,
    uploading: false,
    searchToken: 0,
  };

  function el(id) {
    return document.getElementById(id);
  }

  function esc(value) {
    return App.escapeHtml(value == null ? '' : String(value));
  }

  function deviceName(device) {
    return [device.brand, device.model].filter(Boolean).join(' ') || 'Equipo';
  }

  function deviceSpecs(device) {
    const parts = [];
    if (device.color) parts.push(device.color);
    const memory = device.storage_gb || device.memory_gb;
    if (memory) parts.push(memory + ' GB');
    if (device.condition) parts.push(App.conditionLabel(device.condition));
    return parts.join(' · ');
  }

  function progressText(device) {
    return device.photo_count + ' de ' + (device.max_photos || 4) + ' fotos';
  }

  function phoneIcon() {
    return '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="3" width="12" height="18" rx="2.4"/><path d="M10.5 18h3"/></svg>';
  }

  // -------------------------------------------------------------------------
  // Lista
  // -------------------------------------------------------------------------
  function setTab(tab) {
    local.tab = tab;
    document.querySelectorAll('[data-photo-tab]').forEach(function (button) {
      const active = button.getAttribute('data-photo-tab') === tab;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
    });
  }

  function renderList(devices) {
    const list = el('photos-device-list');
    const searching = el('photos-search').value.trim() !== '';
    if (!devices.length) {
      let message = 'No hay equipos pendientes de fotos.';
      if (searching) message = 'Ningún equipo coincide con la búsqueda.';
      else if (local.tab === 'completos') message = 'Todavía no hay equipos con sus fotos completas.';
      list.innerHTML = '<p class="empty-state"><strong>' + esc(message) + '</strong></p>';
      return;
    }
    list.innerHTML = devices.map(function (device) {
      const cover = device.cover_url
        ? '<img src="' + esc(device.cover_url) + '" alt="" loading="lazy">'
        : phoneIcon();
      let badge = '';
      if (device.pending) {
        badge = '<span class="badge badge-warning">' + esc(progressText(device)) + '</span>';
      } else if (device.photos_required) {
        badge = '<span class="badge badge-success">' + esc(progressText(device)) + '</span>';
      } else {
        badge = '<span class="badge">' + esc(progressText(device)) + '</span>';
      }
      const meta = [device.imei, device.store_name].filter(Boolean).join(' · ');
      return (
        '<button class="photo-device" type="button" data-device-id="' + device.id + '">' +
          '<span class="photo-device-cover">' + cover + '</span>' +
          '<span class="photo-device-body">' +
            '<strong>' + esc(deviceName(device)) + '</strong>' +
            '<span class="muted small">' + esc(meta) + '</span>' +
            (deviceSpecs(device) ? '<span class="muted small">' + esc(deviceSpecs(device)) + '</span>' : '') +
          '</span>' +
          '<span class="photo-device-status">' + badge +
            (device.status === 'vendido' ? '<span class="badge">Vendido</span>' : '') +
          '</span>' +
        '</button>'
      );
    }).join('');
  }

  async function loadList() {
    const token = ++local.searchToken;
    const search = el('photos-search').value.trim();
    const params = new URLSearchParams({ status: local.tab });
    if (search) params.set('search', search);
    const data = await App.api(App.withStoreQuery('/api/device-photos/devices?' + params.toString()));
    if (token !== local.searchToken) return;
    local.minPhotos = data.min_photos || local.minPhotos;
    el('photos-pending-count').textContent = String(data.pending_count || 0);
    document.dispatchEvent(new CustomEvent('monster:photos-pending', { detail: data.pending_count || 0 }));
    renderList(data.devices || []);
  }

  // -------------------------------------------------------------------------
  // Detalle de un equipo
  // -------------------------------------------------------------------------
  function showDetail(show) {
    el('photos-list-view').hidden = show;
    el('photos-detail-view').hidden = !show;
    window.scrollTo(0, 0);
  }

  function renderDetail() {
    const device = local.device;
    if (!device) return;
    el('photo-device-title').textContent = deviceName(device);
    el('photo-device-meta').textContent = [device.imei, device.store_name, deviceSpecs(device)]
      .filter(Boolean).join(' · ');

    const progress = el('photo-device-progress');
    progress.textContent = progressText(device);
    progress.className = 'badge ' + (device.pending ? 'badge-warning' : 'badge-success');

    const full = device.photo_count >= device.max_photos;
    document.querySelectorAll('.photo-pick').forEach(function (label) {
      label.hidden = full;
    });
    el('photo-input-camera').disabled = full;
    el('photo-input-gallery').disabled = full;
    el('photo-limit-hint').textContent = full
      ? 'Ya tiene las ' + device.max_photos + ' fotos permitidas. Borra una si quieres cambiarla.'
      : 'Puedes subir ' + (device.max_photos - device.photo_count) + ' más. Cada equipo admite hasta ' + device.max_photos + ' fotos (mínimo ' + device.min_photos + ').';

    const notice = el('photo-device-notice');
    if (device.pending) {
      const missing = device.min_photos - device.photo_count;
      notice.hidden = false;
      notice.textContent = (missing === 1 ? 'Falta 1 foto' : 'Faltan ' + missing + ' fotos') +
        '. Toma una de frente y otra por detrás, con la pantalla encendida si se puede.';
    } else {
      notice.hidden = true;
    }

    const grid = el('photo-grid');
    if (!device.photos.length) {
      grid.innerHTML = '<p class="empty-state">Este equipo todavía no tiene fotos.</p>';
      return;
    }
    grid.innerHTML = device.photos.slice().reverse().map(function (photo) {
      const when = App.formatDateTime(photo.created_at);
      return (
        '<figure class="photo-item' + (photo.current ? '' : ' is-old') + '">' +
          '<a href="' + esc(photo.url) + '" target="_blank" rel="noopener">' +
            '<img src="' + esc(photo.url) + '" alt="Foto de ' + esc(deviceName(device)) + '" loading="lazy">' +
          '</a>' +
          '<figcaption>' +
            '<span class="muted small">' + esc(when) + (photo.current ? '' : ' · ingreso anterior') + '</span>' +
            (photo.uploaded_by ? '<span class="muted small">' + esc(photo.uploaded_by) + '</span>' : '') +
            '<button class="btn btn-ghost btn-sm" type="button" data-delete-photo="' + photo.id + '">Borrar</button>' +
          '</figcaption>' +
        '</figure>'
      );
    }).join('');
  }

  async function openDevice(deviceId) {
    App.loading('Cargando equipo…');
    try {
      local.device = await App.api('/api/device-photos/devices/' + deviceId);
    } finally {
      App.closeLoading();
    }
    el('photo-upload-status').textContent = '';
    renderDetail();
    showDetail(true);
  }

  function closeDevice() {
    local.device = null;
    showDetail(false);
    loadList().catch(App.showError);
  }

  // -------------------------------------------------------------------------
  // Subida: se reduce la foto en el celular antes de enviarla
  // -------------------------------------------------------------------------
  function loadImage(file) {
    return new Promise(function (resolve, reject) {
      const url = URL.createObjectURL(file);
      const image = new Image();
      image.onload = function () {
        resolve({ image: image, url: url });
      };
      image.onerror = function () {
        URL.revokeObjectURL(url);
        reject(new Error('No se pudo leer la foto.'));
      };
      image.src = url;
    });
  }

  async function compress(file) {
    let loaded;
    try {
      loaded = await loadImage(file);
    } catch (error) {
      // Formatos que el navegador no abre (p. ej. HEIC en Android) se envían tal cual.
      return file;
    }
    const image = loaded.image;
    const scale = Math.min(1, MAX_SIDE / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
    URL.revokeObjectURL(loaded.url);
    const blob = await new Promise(function (resolve) {
      canvas.toBlob(resolve, 'image/jpeg', JPEG_QUALITY);
    });
    if (!blob) return file;
    return blob.size < file.size || file.type !== 'image/jpeg' ? blob : file;
  }

  async function sendPhoto(deviceId, blob) {
    const form = new FormData();
    form.append('photo', blob, 'foto.jpg');
    const headers = Object.assign({ Accept: 'application/json' }, App.storeHeaders());
    const token = App.getCsrf();
    if (token) headers['X-CSRF-Token'] = token;
    const response = await window.fetch('/api/device-photos/devices/' + deviceId + '/photos', {
      method: 'POST',
      credentials: 'same-origin',
      headers: headers,
      body: form,
    });
    let payload = null;
    try {
      payload = await response.json();
    } catch (e) {
      payload = null;
    }
    if (!response.ok || !payload || payload.ok === false) {
      const message = (payload && payload.message) ||
        (response.status === 413 ? 'La foto pesa demasiado.' : 'No se pudo subir la foto.');
      throw new App.ApiError(message, response.status, (payload && payload.errors) || {});
    }
    return payload.data;
  }

  async function uploadFiles(fileList) {
    let files = Array.prototype.slice.call(fileList || []);
    if (!files.length || !local.device || local.uploading) return;
    const room = local.device.max_photos - local.device.photo_count;
    if (files.length > room) {
      App.toast('Solo caben ' + room + (room === 1 ? ' foto más' : ' fotos más') + '. Se suben las primeras.', 'warning');
      files = files.slice(0, Math.max(room, 0));
      if (!files.length) return;
    }
    local.uploading = true;
    const status = el('photo-upload-status');
    const deviceId = local.device.id;
    let done = 0;
    try {
      for (let i = 0; i < files.length; i += 1) {
        status.textContent = 'Subiendo foto ' + (i + 1) + ' de ' + files.length + '…';
        const blob = await compress(files[i]);
        local.device = await sendPhoto(deviceId, blob);
        done += 1;
        renderDetail();
      }
      status.textContent = done === 1 ? 'Foto subida.' : done + ' fotos subidas.';
      if (local.device.photo_count >= local.device.max_photos) {
        App.toast('Listo: el equipo ya tiene sus ' + local.device.max_photos + ' fotos.');
      }
    } catch (error) {
      status.textContent = done ? done + ' fotos subidas antes del error.' : '';
      App.showError(error);
    } finally {
      local.uploading = false;
    }
  }

  async function deletePhoto(photoId) {
    const confirmed = await App.confirm({
      title: '¿Borrar esta foto?',
      text: 'La foto se elimina del equipo y no se puede recuperar.',
      confirmText: 'Borrar',
    });
    if (!confirmed) return;
    local.device = await App.api('/api/device-photos/photos/' + photoId, { method: 'DELETE' });
    renderDetail();
    App.toast('Foto borrada.');
  }

  // -------------------------------------------------------------------------
  // Vitrina para clientes (solo administradores)
  // -------------------------------------------------------------------------
  function vitrinaUrl(link) {
    return window.location.origin + link.path;
  }

  function renderLinks(links) {
    const host = el('vitrina-links');
    if (!links.length) {
      host.innerHTML = '<p class="empty-state">Todavía no hay enlaces activos para esta tienda.</p>';
      return;
    }
    host.innerHTML = links.map(function (link) {
      const url = vitrinaUrl(link);
      const wa = 'https://wa.me/?text=' + encodeURIComponent('Mira los equipos disponibles en ' + link.store_name + ': ' + url);
      const meta = [
        link.store_name,
        'creado ' + App.formatDateTime(link.created_at),
        link.view_count + (link.view_count === 1 ? ' visita' : ' visitas'),
      ].join(' · ');
      return (
        '<div class="vitrina-link">' +
          '<div class="vitrina-link-text">' +
            '<input type="text" readonly value="' + esc(url) + '" aria-label="Enlace de la vitrina" data-select-link>' +
            '<span class="muted small">' + esc(meta) + '</span>' +
          '</div>' +
          '<div class="vitrina-link-actions">' +
            '<button class="btn btn-sm" type="button" data-copy-link="' + esc(url) + '">Copiar</button>' +
            '<a class="btn btn-sm" href="' + esc(url) + '" target="_blank" rel="noopener">Abrir</a>' +
            '<a class="btn btn-sm" href="' + esc(wa) + '" target="_blank" rel="noopener">WhatsApp</a>' +
            '<button class="btn btn-ghost btn-sm" type="button" data-revoke-link="' + link.id + '">Desactivar</button>' +
          '</div>' +
        '</div>'
      );
    }).join('');
  }

  async function loadLinks() {
    if (!App.isAdmin()) return;
    el('vitrina-card').hidden = false;
    const links = await App.api(App.withStoreQuery('/api/vitrina/links'));
    renderLinks(links || []);
  }

  async function copyText(text) {
    try {
      await window.navigator.clipboard.writeText(text);
    } catch (error) {
      const input = document.createElement('textarea');
      input.value = text;
      document.body.appendChild(input);
      input.select();
      document.execCommand('copy');
      input.remove();
    }
    App.toast('Enlace copiado.');
  }

  async function createLink() {
    if (App.isSuper() && !App.currentStoreId()) {
      App.fire({ icon: 'info', title: 'Elige una tienda', text: 'Arriba, en «Tienda», escoge la tienda cuya vitrina quieres compartir.' });
      return;
    }
    const link = await App.api('/api/vitrina/links', {
      method: 'POST',
      body: { store_id: App.currentStoreId() },
    });
    await loadLinks();
    await copyText(vitrinaUrl(link));
  }

  async function revokeLink(linkId) {
    const confirmed = await App.confirm({
      title: '¿Desactivar este enlace?',
      text: 'Quien lo tenga ya no podrá ver la vitrina. Puedes generar uno nuevo cuando quieras.',
      confirmText: 'Desactivar',
    });
    if (!confirmed) return;
    await App.api('/api/vitrina/links/' + linkId, { method: 'DELETE' });
    App.toast('Enlace desactivado.');
    await loadLinks();
  }

  function bindVitrina() {
    el('btn-vitrina-create').addEventListener('click', function () {
      createLink().catch(App.showError);
    });
    el('vitrina-links').addEventListener('click', function (event) {
      const copy = event.target.closest('[data-copy-link]');
      if (copy) copyText(copy.getAttribute('data-copy-link'));
      const revoke = event.target.closest('[data-revoke-link]');
      if (revoke) revokeLink(revoke.getAttribute('data-revoke-link')).catch(App.showError);
      const input = event.target.closest('[data-select-link]');
      if (input) input.select();
    });
  }

  // -------------------------------------------------------------------------
  // Eventos
  // -------------------------------------------------------------------------
  function bindEvents() {
    document.querySelectorAll('[data-photo-tab]').forEach(function (button) {
      button.addEventListener('click', function () {
        setTab(button.getAttribute('data-photo-tab'));
        loadList().catch(App.showError);
      });
    });

    el('btn-photos-refresh').addEventListener('click', function () {
      if (local.device) openDevice(local.device.id).catch(App.showError);
      else loadList().catch(App.showError);
    });

    el('photos-search').addEventListener('input', App.debounce(function () {
      loadList().catch(App.showError);
    }, 300));

    el('btn-photos-cam').addEventListener('click', function () {
      App.openCameraScanner(function (code) {
        el('photos-search').value = code;
        loadList().catch(App.showError);
      });
    });

    el('photos-device-list').addEventListener('click', function (event) {
      const button = event.target.closest('[data-device-id]');
      if (button) openDevice(button.getAttribute('data-device-id')).catch(App.showError);
    });

    el('btn-photos-back').addEventListener('click', closeDevice);

    ['photo-input-camera', 'photo-input-gallery'].forEach(function (id) {
      el(id).addEventListener('change', function (event) {
        const input = event.target;
        uploadFiles(input.files).finally(function () {
          input.value = '';
        });
      });
    });

    el('photo-grid').addEventListener('click', function (event) {
      const button = event.target.closest('[data-delete-photo]');
      if (button) deletePhoto(button.getAttribute('data-delete-photo')).catch(App.showError);
    });
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!PERMISSIONS.some(App.can)) {
      await App.guard(PERMISSIONS[0]);
      return;
    }
    await App.initStorePicker('page-store', function () {
      if (local.device) closeDevice();
      else loadList().catch(App.showError);
      loadLinks().catch(App.showError);
    });
    bindEvents();
    bindVitrina();
    loadLinks().catch(App.showError);
    const params = new URLSearchParams(window.location.search);
    const deviceId = params.get('device');
    await loadList();
    if (deviceId) await openDevice(deviceId);
  }

  document.addEventListener('DOMContentLoaded', function () {
    boot().catch(App.showError);
  });
})(window, document);
