/* Compras de equipos usados */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    purchases: [],
    categories: [],
    person: null,
    itemSeq: 0,
  };

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const node = el(id);
    if (node) node.textContent = value;
  }

  function storeId() {
    return App.currentStoreId();
  }

  // Teléfonos primero: es la categoría con la que abre el formulario.
  function serializedCategories() {
    const isPhone = function (category) {
      return window.DeviceCatalog.kindOfCategory(category.name) === 'phone';
    };
    return local.categories.filter(function (category) {
      return category.is_active && category.control_type === 'serializado' &&
        category.allows_used;
    }).sort(function (a, b) {
      return isPhone(b) - isPhone(a);
    });
  }

  function renderStats() {
    setText('stat-used-count', String(local.purchases.length));
    setText('stat-used-devices', String(local.purchases.reduce(function (total, purchase) {
      return total + Number(purchase.device_count || 0);
    }, 0)));
    const total = local.purchases.reduce(function (sum, purchase) {
      return sum + Number(purchase.total || 0);
    }, 0);
    setText('stat-used-total', App.formatMoney(total));
    setText('purchases-count', local.purchases.length + ' compras');
  }

  function renderPurchases() {
    const tbody = el('purchases-tbody');
    if (!tbody) return;
    renderStats();
    if (!local.purchases.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-state"><strong>Sin compras</strong>Registra la primera compra de equipo usado.</td></tr>';
      return;
    }
    tbody.innerHTML = local.purchases.map(function (purchase) {
      const person = purchase.person;
      return [
        '<tr>',
        '<td>' + App.escapeHtml(App.formatDateTime(purchase.created_at)) + '</td>',
        '<td><strong>' + App.escapeHtml(person ? person.full_name : '—') + '</strong>' +
          '<br><span class="cell-muted">' + App.escapeHtml(person ? person.document_number : '') + '</span></td>',
        '<td class="text-right">' + Number(purchase.device_count || 0) + '</td>',
        '<td class="text-right">' + App.formatMoney(purchase.total) + '</td>',
        '<td>' + App.escapeHtml(App.paymentLabel(purchase.payment_method)) + '</td>',
        '<td>' + App.escapeHtml(purchase.store_name || '—') + '</td>',
        '<td><div class="table-actions">' +
          '<button class="btn btn-ghost btn-sm" type="button" data-action="view" data-id="' + purchase.id + '">Ver</button>' +
          (purchase.label_device_ids && purchase.label_device_ids.length
            ? '<button class="btn btn-ghost btn-sm" type="button" data-action="labels" data-id="' + purchase.id + '">Etiquetas</button>'
            : '') +
        '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function loadPurchases() {
    const params = [storeId() ? 'store_id=' + storeId() : ''];
    const search = (el('purchase-search').value || '').trim();
    if (search) params.push('search=' + encodeURIComponent(search));
    local.purchases = await App.api('/api/purchases/used?' + params.filter(Boolean).join('&'));
    renderPurchases();
  }

  async function loadCategories() {
    local.categories = await App.api('/api/catalog/categories?include_inactive=1');
  }

  // -----------------------------------------------------------------------
  // Personas
  // -----------------------------------------------------------------------
  function renderSelectedPerson() {
    const container = el('selected-person');
    if (!container) return;
    if (!local.person) {
      container.innerHTML = '<span class="muted small">Ninguna persona seleccionada. Busca o registra una.</span>';
      return;
    }
    const person = local.person;
    container.innerHTML = [
      '<div>',
      '  <strong>' + App.escapeHtml(person.full_name) + '</strong>',
      '  <p class="small muted">' + App.escapeHtml(person.document_type + ' ' + person.document_number) +
        (person.phone ? ' · ' + App.escapeHtml(person.phone) : '') + '</p>',
      '</div>',
      '<button class="btn btn-ghost btn-sm" type="button" id="btn-change-person">Cambiar</button>',
    ].join('');
    el('btn-change-person').addEventListener('click', function () {
      local.person = null;
      renderSelectedPerson();
      el('person-search').value = '';
      el('person-search').focus();
    });
  }

  function renderPersonResults(people) {
    const container = el('person-results');
    if (!container) return;
    if (!people.length) {
      container.innerHTML = '<p class="result-empty">Sin coincidencias. Puedes registrar una persona nueva.</p>';
      return;
    }
    container.innerHTML = people.map(function (person) {
      return '<button type="button" class="result-item" data-person-id="' + person.id + '">' +
        '<strong>' + App.escapeHtml(person.full_name) + '</strong>' +
        '<span class="cell-muted">' + App.escapeHtml(person.document_type + ' ' + person.document_number) +
        (person.phone ? ' · ' + App.escapeHtml(person.phone) : '') + '</span>' +
        '</button>';
    }).join('');
  }

  async function searchPeople() {
    const term = (el('person-search').value || '').trim();
    try {
      const people = await App.api('/api/people?limit=20&store_id=' + (storeId() || '') + (term ? '&search=' + encodeURIComponent(term) : ''));
      renderPersonResults(people);
    } catch (error) {
      if (error.status !== 401) renderPersonResults([]);
    }
  }

  function newPersonForm() {
    App.formFire({
      title: 'Registrar persona',
      width: 640,
      html: [
        '<div class="form-grid">',
        '  <div class="form-group">',
        '    <label for="person-doc-type">Tipo de documento</label>',
        '    <select id="person-doc-type">',
        '      <option value="CC">Cédula de ciudadanía</option>',
        '      <option value="CE">Cédula de extranjería</option>',
        '      <option value="NIT">NIT</option>',
        '      <option value="PAS">Pasaporte</option>',
        '    </select>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="person-document">Número de documento <span class="required">*</span></label>',
        '    <input type="text" id="person-document" inputmode="numeric" maxlength="20">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="person-first-name">Nombres <span class="required">*</span></label>',
        '    <input type="text" id="person-first-name" maxlength="100">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="person-last-name">Apellidos <span class="required">*</span></label>',
        '    <input type="text" id="person-last-name" maxlength="100">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="person-phone">Teléfono</label>',
        '    <input type="tel" id="person-phone" maxlength="30">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="person-email">Correo</label>',
        '    <input type="email" id="person-email" maxlength="150">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="person-address">Dirección</label>',
        '    <input type="text" id="person-address" maxlength="200">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="person-notes">Notas</label>',
        '    <textarea id="person-notes" maxlength="2000"></textarea>',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Registrar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const documentNumber = (el('person-document').value || '').trim();
        const firstName = (el('person-first-name').value || '').trim();
        const lastName = (el('person-last-name').value || '').trim();
        if (!/^\d{6,12}$/.test(documentNumber)) {
          window.Swal.showValidationMessage('El número de documento debe tener entre 6 y 12 dígitos.');
          return false;
        }
        if (!firstName || !lastName) {
          window.Swal.showValidationMessage('Escribe nombres y apellidos.');
          return false;
        }
        return {
          document_type: el('person-doc-type').value,
          document_number: documentNumber,
          first_name: firstName,
          last_name: lastName,
          phone: (el('person-phone').value || '').trim(),
          email: (el('person-email').value || '').trim(),
          address: (el('person-address').value || '').trim(),
          notes: (el('person-notes').value || '').trim(),
        };
      },
    }, function (value) {
      return App.api('/api/people', { method: 'POST', body: Object.assign({ store_id: storeId() }, value) });
    }).then(async function (result) {
      if (!result.isConfirmed) return;
      try {
        const person = result.saved;
        local.person = person;
        renderSelectedPerson();
        el('person-results').innerHTML = '';
        el('person-search').value = '';
        App.toast('Persona registrada.');
      } catch (error) {
        App.closeLoading();
        await App.showError(error);
      }
    });
  }

  // -----------------------------------------------------------------------
  // Items de la compra
  // -----------------------------------------------------------------------
  function itemTemplate(indexNumber) {
    const options = serializedCategories().map(function (category) {
      return '<option value="' + category.id + '">' + App.escapeHtml(category.name) + '</option>';
    }).join('');
    return [
      '<div class="purchase-item" data-item="' + indexNumber + '">',
      '  <div class="row-between purchase-item-head">',
      '    <strong>Equipo #' + indexNumber + '</strong>',
      '    <button class="btn btn-danger btn-sm" type="button" data-remove-item>Quitar</button>',
      '  </div>',
      '  <div class="form-grid">',
      '    <div class="form-group">',
      '      <label>Categoría <span class="required">*</span></label>',
      '      <select data-field="category_id">' + options + '</select>',
      '    </div>',
      '    <div class="form-group">',
      '      <label>IMEI / Código <span class="required" data-imei-required>*</span></label>',
      '      <div class="input-with-cam">',
      '        <input type="text" data-field="imei" inputmode="text" maxlength="15" placeholder="15 dígitos o código TAB-/REL-/LAP-">',
      '        <button class="btn-cam-trigger" type="button" data-action="scan-imei-cam" aria-label="Escanear IMEI con cámara" title="Escanear IMEI con cámara">',
      '          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h4l2-3h4l2 3h4a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/><circle cx="12" cy="13" r="4"/></svg>',
      '        </button>',
      '      </div>',
      '      <span class="form-hint" data-imei-hint>Obligatorio: 15 dígitos y validación Luhn.</span>',
      '      <span class="form-hint" data-imei-note hidden></span>',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Marca <span class="required">*</span></label>',
      '      <select data-field="brand"></select>',
      '      <input type="text" data-field="brand_other" maxlength="80" placeholder="Escribe la marca" hidden>',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Modelo <span class="required">*</span></label>',
      '      <select data-field="model"></select>',
      '      <input type="text" data-field="model_other" maxlength="120" placeholder="Escribe el modelo" hidden>',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Color</label>',
      '      <select data-field="color"></select>',
      '      <input type="text" data-field="color_other" maxlength="60" placeholder="Escribe el color" hidden>',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Memoria (GB)</label>',
      '      <select data-field="memory_gb"></select>',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Batería (%)</label>',
      '      <input type="number" data-field="battery_percent" min="0" max="100" step="1">',
      '    </div>',
      '    <div class="form-group" data-sim-group hidden>',
      '      <label>SIM</label>',
      '      <select data-field="sim_type">',
      '        <option value="">Sin definir</option>',
      '        <option value="fisica">Física</option>',
      '        <option value="digital">Digital</option>',
      '      </select>',
      '    </div>',
      itemWarningsHtml(),
      '    <div class="form-group span-2" data-specs-group hidden>',
      '      <label>Ficha técnica del portátil</label>',
      '      <div class="form-grid">',
      '        <div class="form-group">',
      '          <label>Serial del fabricante</label>',
      '          <input type="text" data-field="serial_number" maxlength="120">',
      '        </div>',
      '        <div class="form-group">',
      '          <label>Procesador</label>',
      '          <input type="text" data-field="processor" maxlength="120" placeholder="Ej. Intel Core i7 13ª gen">',
      '        </div>',
      '        <div class="form-group">',
      '          <label>RAM (GB)</label>',
      '          <input type="number" data-field="ram_gb" min="1" max="4096" step="1">',
      '        </div>',
      '        <div class="form-group">',
      '          <label>Almacenamiento (GB)</label>',
      '          <input type="number" data-field="storage_gb" min="1" max="100000" step="1">',
      '        </div>',
      '        <div class="form-group">',
      '          <label>Pantalla (pulgadas)</label>',
      '          <input type="number" data-field="screen_inches" min="0.1" max="40" step="0.1">',
      '        </div>',
      '      </div>',
      '      <span class="form-hint">El código de inventario se genera solo (LAP-000001); el serial real queda en su campo.</span>',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Condición</label>',
      '      <select data-field="condition">',
      '        <option value="recibido">Recibido</option>',
      '        <option value="exhibicion">Exhibición</option>',
      '        <option value="nuevo">Nuevo</option>',
      '      </select>',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Costo de compra <span class="required">*</span></label>',
      '      <input type="number" data-field="purchase_price" min="0" step="0.01" value="0">',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Precio de venta</label>',
      '      <input type="number" data-field="sale_price" min="0" step="0.01" value="0">',
      '    </div>',
      (App.isAdmin() ? [
      '    <div class="form-group">',
      '      <label>Deuda del equipo</label>',
      '      <input type="number" data-field="debt_amount" min="0" step="0.01" value="0">',
      '      <span class="form-hint">Parte del costo que queda pendiente con el vendedor.</span>',
      '    </div>',
      ].join('') : ''),
      '    <div class="form-group span-2">',
      '      <label class="checkbox-row"><input type="checkbox" data-field="repair_pending"><span>Reparación pendiente</span></label>',
      '      <span class="form-hint">El equipo aparecerá en Mantenimientos para enviarlo a servicio.</span>',
      '    </div>',
      '    <div class="form-group span-2">',
      '      <label>Observaciones</label>',
      '      <input type="text" data-field="observations" maxlength="2000">',
      '    </div>',
      '  </div>',
      '</div>',
    ].join('');
  }

  function catalogFields(node) {
    return {
      category: node.querySelector('[data-field="category_id"]'),
      brand: node.querySelector('[data-field="brand"]'),
      brandOther: node.querySelector('[data-field="brand_other"]'),
      model: node.querySelector('[data-field="model"]'),
      modelOther: node.querySelector('[data-field="model_other"]'),
      color: node.querySelector('[data-field="color"]'),
      colorOther: node.querySelector('[data-field="color_other"]'),
      memory: node.querySelector('[data-field="memory_gb"]'),
    };
  }

  function itemCategory(node) {
    const select = node.querySelector('[data-field="category_id"]');
    return local.categories.find(function (category) {
      return category.id === Number(select && select.value);
    }) || null;
  }

  function itemAllowsGeneratedCode(node) {
    const category = itemCategory(node);
    return window.DeviceCatalog.allowsGeneratedSerial(category ? category.name : '');
  }

  function setItemField(node, field, value) {
    const input = node.querySelector('[data-field="' + field + '"]');
    if (!input) return;
    input.value = value === null || value === undefined ? '' : value;
  }

  function syncItemImeiMode(node) {
    const category = itemCategory(node);
    const optional = window.DeviceCatalog.allowsGeneratedSerial(category ? category.name : '');
    const required = node.querySelector('[data-imei-required]');
    const hint = node.querySelector('[data-imei-hint]');
    if (required) required.hidden = optional;
    if (hint) {
      hint.textContent = optional
        ? 'Opcional: si lo dejas vacío se generará un código ' +
          window.DeviceCatalog.generatedPrefix(category ? category.name : '') + '-000001.'
        : 'Obligatorio: 15 dígitos y validación Luhn.';
    }
  }

  // Avisos que muestra el sistema del teléfono (piezas no originales o fallas).
  const DEVICE_WARNINGS = [
    ['camara', 'Aviso de cámara'],
    ['pantalla', 'Aviso de pantalla'],
    ['bateria', 'Aviso de batería'],
    ['face_id', 'Aviso de Face ID'],
  ];

  function itemWarningsHtml() {
    return [
      '    <div class="form-group span-2 device-warnings" data-warnings-group hidden>',
      '      <label class="checkbox-row"><input type="checkbox" data-field="has_warnings"><span>El teléfono tiene avisos</span></label>',
      '      <div class="device-warnings-list" data-warnings-list hidden>',
      DEVICE_WARNINGS.map(function (item) {
        return '        <label class="checkbox-row"><input type="checkbox" data-warning value="' + item[0] + '"><span>' + item[1] + '</span></label>';
      }).join(''),
      '      </div>',
      '      <span class="form-hint">Márcalo si en Ajustes del teléfono aparecen avisos de piezas o fallas. Se verán en Telegram con /buscar.</span>',
      '    </div>',
    ].join('');
  }

  function syncItemWarningsList(node) {
    const toggle = node.querySelector('[data-field="has_warnings"]');
    const list = node.querySelector('[data-warnings-list]');
    if (toggle && list) list.hidden = !toggle.checked;
  }

  function setItemWarnings(node, list) {
    const chosen = Array.isArray(list) ? list : [];
    node.querySelectorAll('[data-warning]').forEach(function (input) {
      input.checked = chosen.indexOf(input.value) !== -1;
    });
    const toggle = node.querySelector('[data-field="has_warnings"]');
    if (toggle) toggle.checked = chosen.length > 0;
    syncItemWarningsList(node);
  }

  function readItemWarnings(node) {
    const group = node.querySelector('[data-warnings-group]');
    const toggle = node.querySelector('[data-field="has_warnings"]');
    if (!group || group.hidden || !toggle || !toggle.checked) return [];
    return Array.prototype.slice.call(node.querySelectorAll('[data-warning]:checked'))
      .map(function (input) { return input.value; });
  }

  function syncItemSimMode(node) {
    const group = node.querySelector('[data-sim-group]');
    if (!group) return;
    const category = itemCategory(node);
    const isPhone = window.DeviceCatalog.kindOfCategory(category ? category.name : '') === 'phone';
    group.hidden = !isPhone;
    if (!isPhone) setItemField(node, 'sim_type', '');
    const warningsGroup = node.querySelector('[data-warnings-group]');
    if (warningsGroup) {
      warningsGroup.hidden = !isPhone;
      if (!isPhone) setItemWarnings(node, []);
    }
  }

  function itemKind(node) {
    const category = itemCategory(node);
    return window.DeviceCatalog.kindOfCategory(category ? category.name : '');
  }

  /* Marcas y modelos de portátiles administradas desde el sistema. */
  const laptopCatalog = { tried: false };

  async function ensureLaptopCatalog() {
    if (laptopCatalog.tried) return;
    laptopCatalog.tried = true;
    try {
      const payload = await App.api('/api/device-catalog/options?kind=laptop');
      window.DeviceCatalog.setDynamicCatalog('laptop', payload);
      el('purchase-items').querySelectorAll('.purchase-item').forEach(function (node) {
        if (itemKind(node) !== 'laptop') return;
        const category = node.querySelector('[data-field="category_id"]');
        if (category) category.dispatchEvent(new window.Event('change'));
      });
    } catch (error) {
      /* Sin catálogo: la marca y el modelo se pueden escribir a mano. */
    }
  }

  function syncItemSpecsMode(node) {
    const group = node.querySelector('[data-specs-group]');
    if (!group) return;
    const isLaptop = itemKind(node) === 'laptop';
    group.hidden = !isLaptop;
    if (!isLaptop) {
      ['serial_number', 'processor', 'ram_gb', 'storage_gb', 'screen_inches'].forEach(function (field) {
        setItemField(node, field, '');
      });
      return;
    }
    ensureLaptopCatalog();
  }

  async function lookupItemImei(node) {
    if (!node || !node.isConnected) return;
    const input = node.querySelector('[data-field="imei"]');
    const note = node.querySelector('[data-imei-note]');
    if (!input || !note) return;
    const value = String(input.value || '').trim();
    note.hidden = true;
    note.textContent = '';
    note.classList.remove('text-danger', 'text-success');
    if (!/^\d{15}$/.test(value) && !window.DeviceCatalog.isGeneratedSerial(value)) return;
    try {
      const result = await App.api('/api/inventory/devices/lookup?imei=' + encodeURIComponent(value));
      const device = result && result.found ? result.device : null;
      if (!device || !note.isConnected) return;
      const label = result.serial_label || window.DeviceCatalog.serialLabel(value);
      if (!result.reactivable) {
        note.hidden = false;
        note.classList.add('text-danger');
        note.textContent = 'Este ' + label.toLowerCase() + ' ya está registrado (' +
          App.deviceStatusLabel(device.status) + '). No se puede volver a ingresar.';
        return;
      }
      note.hidden = false;
      note.classList.add('text-success');
      note.textContent = 'Equipo encontrado: se reactivará al guardar. Revisa los datos traídos.';
      window.DeviceCatalog.apply(catalogFields(node), device);
      setItemField(node, 'battery_percent', device.battery_percent);
      setItemField(node, 'sale_price', device.sale_price);
      setItemField(node, 'sim_type', device.sim_type);
      setItemWarnings(node, device.warnings);
      if (device.condition) setItemField(node, 'condition', device.condition);
      setItemField(node, 'serial_number', device.serial_number);
      setItemField(node, 'processor', device.processor);
      setItemField(node, 'ram_gb', device.ram_gb);
      setItemField(node, 'storage_gb', device.storage_gb);
      setItemField(node, 'screen_inches', device.screen_inches);
      syncItemImeiMode(node);
      syncItemSimMode(node);
      syncItemSpecsMode(node);
    } catch (error) {
      if (error.status !== 401 && error.status !== 403) {
        note.hidden = false;
        note.textContent = 'No se pudo consultar el equipo. Puedes continuar manualmente.';
      }
    }
  }

  function bindItemCatalog(node) {
    if (!node) return;
    window.DeviceCatalog.bindForm(catalogFields(node));
    syncItemImeiMode(node);
    syncItemSimMode(node);
    syncItemSpecsMode(node);
    const hasWarnings = node.querySelector('[data-field="has_warnings"]');
    if (hasWarnings) {
      hasWarnings.addEventListener('change', function () {
        syncItemWarningsList(node);
      });
    }
    const category = node.querySelector('[data-field="category_id"]');
    if (category) {
      category.addEventListener('change', function () {
        syncItemImeiMode(node);
        syncItemSimMode(node);
        syncItemSpecsMode(node);
        lookupItemImei(node);
      });
    }
    const imei = node.querySelector('[data-field="imei"]');
    if (imei) {
      imei.addEventListener('input', App.debounce(function () {
        lookupItemImei(node);
      }, 450));
    }
    const camBtn = node.querySelector('[data-action="scan-imei-cam"]');
    if (camBtn) {
      camBtn.addEventListener('click', function () {
        App.openCameraScanner(function (code) {
          if (imei) {
            imei.value = code;
            lookupItemImei(node);
          }
        }, { title: 'Compras · Escanear IMEI del equipo' }).catch(function (err) {
          console.warn('Camera scanner:', err);
        });
      });
    }
  }

  function addItem() {
    const container = el('purchase-items');
    if (!container) return;
    local.itemSeq += 1;
    const wrapper = document.createElement('div');
    wrapper.innerHTML = itemTemplate(local.itemSeq);
    container.appendChild(wrapper.firstElementChild);
    updateTotal();
    const items = container.querySelectorAll('.purchase-item');
    const newest = items[items.length - 1];
    if (newest) {
      bindItemCatalog(newest);
      const imei = newest.querySelector('[data-field="imei"]');
      if (imei) imei.focus();
    }
  }

  function itemCount() {
    return el('purchase-items').querySelectorAll('.purchase-item').length;
  }

  function collectItems() {
    const items = [];
    const seen = {};
    let error = null;
    el('purchase-items').querySelectorAll('.purchase-item').forEach(function (node, index) {
      const value = function (field) {
        const input = node.querySelector('[data-field="' + field + '"]');
        return input ? String(input.value || '').trim() : '';
      };
      const repairPending = node.querySelector('[data-field="repair_pending"]');
      const imei = value('imei');
      const brand = window.DeviceCatalog.read(node.querySelector('[data-field="brand"]'), node.querySelector('[data-field="brand_other"]'));
      const model = window.DeviceCatalog.read(node.querySelector('[data-field="model"]'), node.querySelector('[data-field="model_other"]'));
      const color = window.DeviceCatalog.read(node.querySelector('[data-field="color"]'), node.querySelector('[data-field="color_other"]'));
      const purchasePrice = Number(value('purchase_price') || 0);
      const debtAmount = App.isAdmin() ? Number(value('debt_amount') || 0) : 0;
      const hasWarningsBox = node.querySelector('[data-field="has_warnings"]');
      const warnings = readItemWarnings(node);
      const optional = itemAllowsGeneratedCode(node);
      if (!value('category_id')) error = 'Selecciona la categoría del equipo #' + (index + 1) + '.';
      else if (!imei && !optional) error = 'El IMEI del equipo #' + (index + 1) + ' es obligatorio para esta categoría.';
      else if (imei && !/^\d{15}$/.test(imei) && !window.DeviceCatalog.isGeneratedSerial(imei)) {
        error = 'El IMEI del equipo #' + (index + 1) + ' debe tener 15 dígitos (o un código TAB-/REL-/LAP- válido).';
      } else if (imei && seen[imei]) error = 'El ' + window.DeviceCatalog.serialLabel(imei).toLowerCase() + ' ' + imei + ' está repetido.';
      else if (!brand || !model) error = 'Selecciona marca y modelo del equipo #' + (index + 1) + '.';
      else if (!(purchasePrice > 0)) error = 'El costo del equipo #' + (index + 1) + ' debe ser mayor que cero.';
      else if (debtAmount < 0 || debtAmount > purchasePrice) {
        error = 'La deuda del equipo #' + (index + 1) + ' debe estar entre cero y su costo.';
      } else if (hasWarningsBox && hasWarningsBox.checked && !warnings.length && !node.querySelector('[data-warnings-group]').hidden) {
        error = 'Selecciona al menos un aviso del equipo #' + (index + 1) + ' o desmarca «El teléfono tiene avisos».';
      }
      if (error) return;
      if (imei) seen[imei] = true;
      const specsGroup = node.querySelector('[data-specs-group]');
      const item = {
        category_id: Number(value('category_id')),
        imei: imei || null,
        brand: brand,
        model: model,
        color: color,
        memory_gb: value('memory_gb') ? Number(value('memory_gb')) : null,
        battery_percent: value('battery_percent') ? Number(value('battery_percent')) : null,
        condition: value('condition') || 'recibido',
        repair_pending: Boolean(repairPending && repairPending.checked),
        sim_type: value('sim_type') || null,
        warnings: warnings,
        purchase_price: purchasePrice,
        sale_price: Number(value('sale_price') || 0),
        debt_amount: debtAmount,
        observations: value('observations'),
      };
      if (specsGroup && !specsGroup.hidden) {
        item.serial_number = value('serial_number') || null;
        item.processor = value('processor') || null;
        item.ram_gb = value('ram_gb') ? Number(value('ram_gb')) : null;
        item.storage_gb = value('storage_gb') ? Number(value('storage_gb')) : null;
        item.screen_inches = value('screen_inches') ? Number(value('screen_inches')) : null;
      }
      items.push(item);
    });
    return { items: items, error: error };
  }

  /* El total es la suma de los costos escritos, aunque el equipo todavía no
     tenga IMEI o marca: el usuario debe ver cuánto va pagando mientras llena
     la ficha. La validación completa sigue viviendo en collectItems(). */
  function updateTotal() {
    const container = el('purchase-items');
    if (!container) return;
    let total = 0;
    let debt = 0;
    container.querySelectorAll('[data-field="purchase_price"]').forEach(function (input) {
      const value = Number(String(input.value || '').replace(',', '.'));
      if (Number.isFinite(value) && value > 0) total += value;
    });
    container.querySelectorAll('[data-field="debt_amount"]').forEach(function (input) {
      const value = Number(String(input.value || '').replace(',', '.'));
      if (Number.isFinite(value) && value > 0) debt += value;
    });
    setText('purchase-total', App.formatMoney(total));
    const hint = el('purchase-debt-hint');
    if (hint) hint.hidden = debt <= 0;
    setText('purchase-debt-total', App.formatMoney(debt));
  }

  function resetPurchaseForm() {
    local.person = null;
    local.itemSeq = 0;
    renderSelectedPerson();
    el('person-search').value = '';
    el('person-results').innerHTML = '';
    el('purchase-items').innerHTML = '';
    el('purchase-payment').value = 'efectivo';
    el('purchase-notes').value = '';
    addItem();
    updateTotal();
  }

  async function openPanel() {
    if (!serializedCategories().length) {
      await App.fire({
        icon: 'info',
        title: 'Sin categorías para usados',
        text: 'Necesitas una categoría serializada con la opción de usados activa.',
      });
      return;
    }
    el('purchase-panel').hidden = false;
    resetPurchaseForm();
    el('purchase-panel').scrollIntoView({ behavior: 'smooth', block: 'start' });
    App.focusScanner('#person-search');
  }

  function closePanel() {
    el('purchase-panel').hidden = true;
  }

  async function savePurchase() {
    if (!storeId()) {
      await App.fire({
        icon: 'info',
        title: 'Selecciona una tienda',
        text: 'La compra debe registrarse en una tienda concreta.',
      });
      return;
    }
    if (!local.person) {
      await App.fire({
        icon: 'warning',
        title: 'Falta la persona',
        text: 'Busca y selecciona a la persona que vende, o regístrala.',
      });
      return;
    }
    const collected = collectItems();
    if (collected.error) {
      await App.fire({ icon: 'warning', title: 'Revisa los equipos', text: collected.error });
      return;
    }
    if (!collected.items.length) {
      await App.fire({ icon: 'warning', title: 'Sin equipos', text: 'Agrega al menos un equipo.' });
      return;
    }

    App.loading('Guardando compra…');
    try {
      const purchase = await App.api('/api/purchases/used', {
        method: 'POST',
        body: {
          store_id: storeId(),
          person_id: local.person.id,
          payment_method: el('purchase-payment').value,
          notes: (el('purchase-notes').value || '').trim(),
          items: collected.items,
        },
      });
      App.closeLoading();
      closePanel();
      await loadPurchases();
      const ids = purchase.label_device_ids || [];
      const result = await App.fire({
        icon: 'success',
        title: 'Compra registrada',
        html: '<p>' + collected.items.length + ' equipo(s) ingresaron al inventario.</p>' +
          '<p class="small muted">Total: <strong>' + App.formatMoney(purchase.total) + '</strong></p>',
        showCancelButton: ids.length > 0,
        confirmButtonText: ids.length ? 'Imprimir etiquetas' : 'Entendido',
        cancelButtonText: 'Cerrar',
        reverseButtons: true,
      });
      if (result.isConfirmed && ids.length) {
        window.location.href = '/etiquetas?devices=' + ids.join(',');
      }
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Detalle
  // -----------------------------------------------------------------------
  function purchaseDetail(purchase) {
    const rows = (purchase.items || []).map(function (item) {
      const device = item.device || {};
      const serial = device.imei
        ? window.DeviceCatalog.serialLabel(device.imei) + ' ' + device.imei
        : '—';
      return '<tr>' +
        '<td><strong>' + App.escapeHtml(device.brand ? device.brand + ' ' + device.model : item.description) + '</strong>' +
          '<br><span class="cell-muted mono">' + App.escapeHtml(serial) + '</span></td>' +
        '<td>' + App.escapeHtml(device.condition ? App.conditionLabel(device.condition) : '—') + '</td>' +
        '<td>' + (device.repair_pending
          ? '<span class="badge badge-warning">Pendiente</span>'
          : '<span class="muted">—</span>') + '</td>' +
        '<td class="text-right">' + App.formatMoney(item.unit_cost) + '</td>' +
        '</tr>';
    }).join('');
    return [
      '<div class="stack">',
      '<div class="row-between"><span class="muted small">Fecha</span><strong>' + App.escapeHtml(App.formatDateTime(purchase.created_at)) + '</strong></div>',
      '<div class="row-between"><span class="muted small">Persona</span><strong>' +
        App.escapeHtml(purchase.person ? purchase.person.full_name : '—') + '</strong></div>',
      '<div class="row-between"><span class="muted small">Documento</span><strong>' +
        App.escapeHtml(purchase.person ? purchase.person.document_number : '—') + '</strong></div>',
      '<div class="row-between"><span class="muted small">Pago</span><strong>' +
        App.escapeHtml(App.paymentLabel(purchase.payment_method)) + '</strong></div>',
      '<div class="row-between"><span class="muted small">Total</span><strong>' +
        App.formatMoney(purchase.total) + '</strong></div>',
      purchase.debt_total > 0
        ? '<div class="row-between"><span class="muted small">Deuda generada</span><strong>' +
          App.formatMoney(purchase.debt_total) + '</strong></div>'
        : '',
      purchase.notes ? '<div><span class="muted small">Notas</span><p>' + App.escapeHtml(purchase.notes) + '</p></div>' : '',
      '<div class="table-wrap"><table><thead><tr><th>Equipo</th><th>Condición</th><th>Reparación</th><th class="text-right">Costo</th></tr></thead>' +
        '<tbody>' + (rows || '<tr><td colspan="4" class="empty-state">Sin equipos</td></tr>') + '</tbody></table></div>',
      '</div>',
    ].join('');
  }

  async function viewPurchase(id) {
    try {
      const purchase = await App.api('/api/purchases/used/' + id);
      const ids = purchase.label_device_ids || [];
      const result = await App.fire({
        title: 'Compra #' + purchase.id,
        html: purchaseDetail(purchase),
        width: 720,
        showCancelButton: ids.length > 0,
        confirmButtonText: ids.length ? 'Imprimir etiquetas' : 'Cerrar',
        cancelButtonText: 'Cerrar',
        reverseButtons: true,
      });
      if (result.isConfirmed && ids.length) {
        window.location.href = '/etiquetas?devices=' + ids.join(',');
      }
    } catch (error) {
      await App.showError(error);
    }
  }

  function bindEvents() {
    el('btn-purchases-refresh').addEventListener('click', function () {
      loadPurchases().catch(App.showError);
    });
    el('btn-new-purchase').addEventListener('click', function () {
      openPanel().catch(App.showError);
    });
    el('btn-cancel-purchase').addEventListener('click', closePanel);
    el('btn-cancel-purchase-top').addEventListener('click', closePanel);
    el('btn-save-purchase').addEventListener('click', function () {
      savePurchase().catch(App.showError);
    });
    el('purchase-search').addEventListener('input', App.debounce(function () {
      loadPurchases().catch(App.showError);
    }, 350));

    el('btn-add-item').addEventListener('click', function () {
      if (itemCount() >= 50) {
        App.toast('Máximo 50 equipos por compra.', 'warning');
        return;
      }
      addItem();
    });
    el('purchase-items').addEventListener('click', function (event) {
      const button = event.target.closest('[data-remove-item]');
      if (!button) return;
      if (itemCount() <= 1) {
        App.toast('La compra necesita al menos un equipo.', 'warning');
        return;
      }
      button.closest('.purchase-item').remove();
      updateTotal();
    });
    el('purchase-items').addEventListener('input', updateTotal);
    el('purchase-items').addEventListener('change', updateTotal);

    el('btn-new-person').addEventListener('click', newPersonForm);
    el('person-search').addEventListener('input', App.debounce(searchPeople, 300));
    el('person-search').addEventListener('focus', function () {
      if (!el('person-results').children.length) searchPeople();
    });
    el('person-results').addEventListener('click', function (event) {
      const button = event.target.closest('[data-person-id]');
      if (!button) return;
      const id = Number(button.getAttribute('data-person-id'));
      App.api('/api/people/' + id).then(function (person) {
        local.person = person;
        renderSelectedPerson();
        el('person-results').innerHTML = '';
        el('person-search').value = '';
      }).catch(App.showError);
    });

    el('purchases-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const purchase = local.purchases.find(function (item) {
        return item.id === Number(button.getAttribute('data-id'));
      });
      if (!purchase) return;
      if (button.getAttribute('data-action') === 'view') {
        viewPurchase(purchase.id);
      } else if (purchase.label_device_ids && purchase.label_device_ids.length) {
        window.location.href = '/etiquetas?devices=' + purchase.label_device_ids.join(',');
      }
    });
  }

  async function handlePrefillFromUrl() {
    const params = new URLSearchParams(window.location.search);
    if (params.get('new') !== '1') return;
    await openPanel();
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('purchases_used'))) return;

    try {
      await App.initStorePicker('page-store', function () {
        // Las personas son de cada tienda: la elegida no sirve en la otra.
        local.person = null;
        renderSelectedPerson();
        el('person-results').innerHTML = '';
        el('person-search').value = '';
        loadPurchases().catch(App.showError);
      });
      await loadCategories();
      bindEvents();
      await loadPurchases();
      await handlePrefillFromUrl();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
