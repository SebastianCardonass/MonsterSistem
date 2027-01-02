/*
 * MONSTER - Garantías.
 *
 * Recibe equipos vendidos, imprime el ticket de reclamo y permite cambiarlos por
 * otro equipo del inventario. Ambos lados del cambio se valoran a costo de compra
 * y solo se cobra la diferencia cuando el equipo entregado cuesta más.
 */
(function (window, document) {
  'use strict';

  const local = {
    claims: [],
    summary: null,
    people: [],
    repairTypes: [],
    categories: [],
    formLoaded: false,
    lookup: null,
    saving: false,
    looking: false,
  };

  const STATUS_LABELS = {
    recibida: 'Recibida',
    en_reparacion: 'En reparación',
    lista: 'Lista para entregar',
    entregado: 'Entregada',
    cambiado: 'Cambiada',
    anulado: 'Anulada',
  };

  const RESPONSIBLES = [
    ['', 'Por definir en la revisión'],
    ['local', 'El local'],
    ['cliente', 'El cliente'],
    ['compartido', 'El local y el cliente'],
  ];

  const ADVANCE = {
    recibida: { status: 'en_reparacion', label: 'A reparación' },
    en_reparacion: { status: 'lista', label: 'Marcar listo' },
    lista: { status: 'entregado', label: 'Entregar' },
  };

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const node = el(id);
    if (node) node.textContent = value;
  }

  function withStore(path) {
    const storeId = App.currentStoreId();
    if (!storeId) return path;
    return path + (path.indexOf('?') === -1 ? '?' : '&') + 'store_id=' + encodeURIComponent(storeId);
  }

  function money(value) {
    return App.formatMoney(value);
  }

  function escapeHtml(value) {
    return App.escapeHtml(value === null || value === undefined ? '' : value);
  }

  function dateText(value) {
    if (!value) return '—';
    const text = String(value);
    // Una fecha sin hora se parsea como medianoche UTC y el formato local la
    // retrasa un día; se ancla al mediodía igual que en reportes.
    return App.formatDateTime(text.length === 10 ? text + 'T12:00:00Z' : text, true);
  }

  function statusLabel(status) {
    return STATUS_LABELS[status] || status || '—';
  }

  function responsibleLabel(value) {
    return RESPONSIBLES.find(function (item) { return item[0] === (value || ''); })[1];
  }

  /* El cliente responde por el daño y todavía no se le ha cobrado. */
  function owesCharge(claim) {
    return ['cliente', 'compartido'].indexOf(claim.responsible) !== -1 && !(Number(claim.charge_amount) > 0);
  }

  function isOpen(claim) {
    return Object.prototype.hasOwnProperty.call(ADVANCE, claim.status);
  }

  function claimTitle(claim) {
    if (claim.device && claim.device.title) return claim.device.title;
    return 'Equipo sin ficha';
  }

  function claimMeta(claim) {
    const device = claim.device || {};
    const serial = [claim.device_serial_label, device.imei].filter(Boolean).join(' ');
    const parts = [claim.claim_number, serial].filter(Boolean);
    if (claim.repair_type_name) parts.push(claim.repair_type_name);
    return parts.join(' · ');
  }

  function openTicket(claim, auto) {
    if (!claim || !claim.ticket_path) return;
    const url = claim.ticket_path + (auto ? '?auto=1' : '');
    window.open(url, '_blank', 'noopener');
  }

  // -----------------------------------------------------------------------
  // Resumen
  // -----------------------------------------------------------------------
  function renderSummary() {
    const summary = local.summary || {};
    setText('gar-open-count', String(summary.open_count || 0));
    setText(
      'gar-summary-hint',
      (summary.claim_count || 0) + ' reclamos registrados · ' +
        (summary.anulado_count || 0) + ' anulados · ' +
        money(summary.customer_charged) + ' cobrado por daños del cliente'
    );
    setText('gar-received-count', String(summary.recibida_count || 0));
    setText('gar-repair-count', String(summary.en_reparacion_count || 0));
    setText('gar-ready-count', String(summary.lista_count || 0));
    setText('gar-delivered-count', String(summary.entregado_count || 0));
    setText('gar-exchanged-count', String(summary.cambiado_count || 0));
    setText('gar-charged', money(summary.difference_charged || 0));
  }

  // -----------------------------------------------------------------------
  // Listado
  // -----------------------------------------------------------------------
  function renderClaims() {
    const container = el('gar-list');
    if (!container) return;

    setText('gar-count', local.claims.length + (local.claims.length === 1 ? ' reclamo' : ' reclamos'));

    if (!local.claims.length) {
      container.innerHTML =
        '<div class="empty-state">' +
          '<strong>Sin reclamos que mostrar</strong>' +
          '<p>Registra el primero con "Recibir equipo" o ajusta los filtros.</p>' +
        '</div>';
      return;
    }

    container.innerHTML = local.claims.map(function (claim) {
      const device = claim.device || {};
      const advance = ADVANCE[claim.status];
      const difference = Number(claim.difference || 0);
      const third = difference > 0
        ? '<div><span>Diferencia cobrada</span><strong>' + money(difference) + '</strong></div>'
        : '<div><span>Venta origen</span><strong>' + escapeHtml(claim.is_pre_system ? 'Venta previa' : (claim.sale_receipt_number || '—')) + '</strong></div>';

      const preBadge = claim.is_pre_system
        ? '<span class="badge" style="background: rgba(255, 255, 255, 0.1); margin-left: 6px; font-size: 10px;">Venta previa</span>'
        : '';
      const rtBadge = claim.repair_type_name
        ? '<span class="badge" style="background: rgba(225, 29, 46, 0.15); color: #ff5263; margin-left: 6px; font-size: 10px;">' + escapeHtml(claim.repair_type_name) + '</span>'
        : '';

      return (
        '<article class="debt-card" data-id="' + claim.id + '">' +
          '<div class="debt-card-head">' +
            '<div class="debt-object">' +
              '<span class="debt-object-mark" aria-hidden="true">' +
                '<svg viewBox="0 0 24 24"><path d="M12 3 5 5.6v5.6c0 4.3 2.9 7.5 7 9.2 4.1-1.7 7-4.9 7-9.2V5.6z"/><path d="m9.2 12 2 2 3.6-3.8"/></svg>' +
              '</span>' +
              '<div>' +
                '<strong class="debt-title">' + escapeHtml(claimTitle(claim)) + preBadge + rtBadge + '</strong>' +
                '<span class="debt-meta mono">' + escapeHtml(claimMeta(claim)) + '</span>' +
              '</div>' +
            '</div>' +
            '<span class="badge gar-badge-' + escapeHtml(claim.status) + '">' + statusLabel(claim.status) + '</span>' +
          '</div>' +
          '<div class="debt-amounts">' +
            '<div><span>Recibido</span><strong>' + escapeHtml(dateText(claim.received_at)) + '</strong></div>' +
            '<div><span>Cobertura vence</span><strong>' + escapeHtml(dateText(claim.warranty_expires_on)) + '</strong></div>' +
            third +
          '</div>' +
          '<div class="debt-card-foot">' +
            '<div class="debt-creditor">' +
              '<span>Cliente</span>' +
              '<strong>' + escapeHtml(claim.customer_name || '—') + '</strong>' +
            '</div>' +
            '<div class="debt-due">' +
              '<span>Falla reportada</span>' +
              '<strong>' + escapeHtml(claim.reported_fault || '—') + '</strong>' +
            '</div>' +
            '<div class="debt-actions">' +
              '<button class="btn btn-ghost btn-sm" type="button" data-action="detail" data-id="' + claim.id + '">Detalle</button>' +
              '<button class="btn btn-ghost btn-sm" type="button" data-action="ticket" data-id="' + claim.id + '">Recibo</button>' +
              (isOpen(claim)
                ? '<button class="btn btn-primary btn-sm" type="button" data-action="exchange" data-id="' + claim.id + '" title="Cambiar por otro equipo del inventario">Cambiar equipo</button>'
                : '') +
              (advance
                ? '<button class="btn btn-ghost btn-sm" type="button" data-action="advance" data-id="' + claim.id + '">' + advance.label + '</button>'
                : '') +
            '</div>' +
          '</div>' +
        '</article>'
      );
    }).join('');
  }

  function findClaim(id) {
    return local.claims.find(function (claim) {
      return String(claim.id) === String(id);
    }) || null;
  }

  async function loadSummary() {
    local.summary = await App.api(withStore('/api/warranties/summary'));
    renderSummary();
  }

  async function loadClaims() {
    const query = [
      'limit=200',
    ];
    const search = (el('gar-search').value || '').trim();
    const status = el('gar-status').value;
    if (search) query.push('search=' + encodeURIComponent(search));
    if (status) query.push('status=' + encodeURIComponent(status));
    const storeId = App.currentStoreId();
    if (storeId) query.push('store_id=' + encodeURIComponent(storeId));

    local.claims = await App.api('/api/warranties?' + query.join('&'));
    renderClaims();
  }

  async function loadAll() {
    await Promise.all([loadSummary(), loadClaims()]);
  }

  // -----------------------------------------------------------------------
  // Alta del reclamo
  // -----------------------------------------------------------------------
  async function loadFormOptions() {
    if (local.formLoaded) return;
    const [people, options] = await Promise.all([
      App.api(withStore('/api/people?limit=500')).catch(function () { return []; }),
      App.api(withStore('/api/warranties/options')).catch(function () { return { repair_types: [], categories: [] }; }),
    ]);
    local.people = people || [];
    local.repairTypes = (options && options.repair_types) || [];
    local.categories = (options && options.categories) || [];

    const select = el('gar-person');
    if (select) {
      select.innerHTML = '<option value="">Sin vincular</option>' +
        local.people.map(function (person) {
          return '<option value="' + person.id + '">' +
            escapeHtml(person.full_name + (person.document_number ? ' · ' + person.document_number : '')) +
            '</option>';
        }).join('');
    }

    const rtSelect = el('gar-repair-type');
    if (rtSelect) {
      rtSelect.innerHTML = '<option value="">Selecciona el tipo de reparación</option>' +
        local.repairTypes.map(function (rt) {
          return '<option value="' + rt.id + '">' + escapeHtml(rt.name) + '</option>';
        }).join('');
    }

    const catSelect = el('gar-category');
    if (catSelect) {
      catSelect.innerHTML = local.categories.map(function (cat) {
        return '<option value="' + cat.id + '"' + (cat.name.toLowerCase().includes('tel') ? ' selected' : '') + '>' +
          escapeHtml(cat.name) + '</option>';
      }).join('');
    }
    local.formLoaded = true;
  }

  function togglePreSystemFields(active) {
    ['grp-gar-brand', 'grp-gar-model', 'grp-gar-color', 'grp-gar-memory', 'grp-gar-category', 'grp-gar-purchase-price'].forEach(function (id) {
      const node = el(id);
      if (node) node.hidden = !active;
    });
    const hint = el('gar-code-hint');
    if (hint) {
      hint.textContent = active
        ? 'Escribe el IMEI o serial del equipo vendido antes de usar el sistema.'
        : 'Escríbelo o escanéalo tal como quedó registrado al vender el equipo.';
    }
    const expiredGroup = el('gar-expired-group');
    if (expiredGroup && active) expiredGroup.hidden = true;
    if (active) {
      const box = el('gar-device-info');
      if (box) box.hidden = true;
    }
  }

  function renderLookup() {
    const box = el('gar-device-info');
    const expiredGroup = el('gar-expired-group');
    if (!box) return;
    const data = local.lookup;

    if (!data) {
      box.hidden = true;
      box.innerHTML = '';
      if (expiredGroup) expiredGroup.hidden = true;
      return;
    }

    const cells = [];
    cells.push('<div><span>Estado del equipo</span><strong>' + escapeHtml(App.deviceStatusLabel(data.status)) + '</strong></div>');
    cells.push('<div><span>Cobertura</span><strong>' + (data.warranty_days || 0) + ' días</strong></div>');
    if (data.sale) {
      cells.push('<div><span>Venta origen</span><strong>' + escapeHtml(data.sale.receipt_number) + '</strong></div>');
      cells.push('<div><span>Vendido el</span><strong>' + escapeHtml(dateText(data.sold_on)) + '</strong></div>');
      cells.push('<div><span>Vence garantía</span><strong>' + escapeHtml(dateText(data.warranty_expires_on)) + '</strong></div>');
      cells.push('<div><span>Días restantes</span><strong>' + (data.days_left === null || data.days_left === undefined ? '—' : data.days_left) + '</strong></div>');
    }
    if (data.purchase_price !== null && data.purchase_price !== undefined) {
      cells.push('<div><span>Costo de compra</span><strong>' + money(data.purchase_price) + '</strong></div>');
    }
    cells.push('<div><span>Reclamos previos</span><strong>' + (data.previous_claims || 0) + '</strong></div>');

    let flag = '';
    if (data.open_claim) {
      flag = '<div class="gar-flag is-info">Este equipo ya tiene el reclamo <strong>' +
        escapeHtml(data.open_claim.claim_number) + '</strong> en estado ' +
        escapeHtml(statusLabel(data.open_claim.status)) + '. Ciérralo antes de abrir otro.</div>';
    } else if (data.reason) {
      flag = '<div class="gar-flag">' + escapeHtml(data.reason) + '</div>';
    } else if (data.in_warranty) {
      flag = '<div class="gar-flag is-ok">Dentro de vigencia: faltan ' + data.days_left +
        ' días para que cierre la cobertura.</div>';
    }

    box.innerHTML =
      '<strong class="gar-device-title">' + escapeHtml(data.title || 'Equipo') + '</strong>' +
      '<span class="gar-device-sub mono">' + escapeHtml(
        [data.serial_label, data.imei].filter(Boolean).join(' ') + (data.store_name ? ' · ' + data.store_name : '')
      ) + '</span>' +
      '<div class="gar-device-grid">' + cells.join('') + '</div>' +
      flag;
    box.hidden = false;

    const canExpire = !data.open_claim && !!data.sale && data.in_warranty === false && App.isAdmin();
    if (expiredGroup) {
      expiredGroup.hidden = !canExpire;
      if (!canExpire) el('gar-allow-expired').checked = false;
    }

    if (data.customer_name && !el('gar-customer').value) {
      el('gar-customer').value = data.customer_name;
    }
  }

  async function doLookup() {
    if (local.looking) return;
    const code = (el('gar-code').value || '').trim();
    if (!code) {
      el('gar-device-info').hidden = true;
      local.lookup = null;
      return;
    }
    local.looking = true;
    el('btn-gar-lookup').disabled = true;
    try {
      local.lookup = await App.api('/api/warranties/lookup?imei=' + encodeURIComponent(code));
      renderLookup();
    } catch (error) {
      local.lookup = null;
      el('gar-device-info').hidden = true;
      if (error.status === 404) {
        const ask = await App.fire({
          icon: 'question',
          title: 'Equipo no encontrado en el sistema',
          text: 'No hay ninguna venta ni equipo registrado con ese IMEI. ¿Fue vendido antes de que estuviera el sistema?',
          showCancelButton: true,
          confirmButtonText: 'Sí, registrar como venta previa',
          cancelButtonText: 'Cancelar',
          reverseButtons: true,
        });
        if (ask && ask.isConfirmed) {
          const preBox = el('gar-pre-system');
          if (preBox) preBox.checked = true;
          togglePreSystemFields(true);
          const brandInput = el('gar-brand');
          if (brandInput) brandInput.focus();
        }
      } else {
        await App.showError(error);
      }
    } finally {
      local.looking = false;
      el('btn-gar-lookup').disabled = false;
    }
  }

  function resetForm() {
    local.lookup = null;
    el('gar-code').value = '';
    el('gar-person').value = '';
    el('gar-customer').value = '';
    el('gar-fault').value = '';
    el('gar-notes').value = '';
    el('gar-responsible').value = '';
    el('gar-allow-expired').checked = false;
    const preBox = el('gar-pre-system');
    if (preBox) preBox.checked = false;
    if (el('gar-brand')) el('gar-brand').value = '';
    if (el('gar-model')) el('gar-model').value = '';
    if (el('gar-color')) el('gar-color').value = '';
    if (el('gar-memory')) el('gar-memory').value = '';
    if (el('gar-purchase-price')) el('gar-purchase-price').value = '';
    if (el('gar-repair-type')) el('gar-repair-type').value = '';
    togglePreSystemFields(false);
    renderLookup();
  }

  async function openPanel() {
    el('gar-panel').hidden = false;
    resetForm();
    try {
      await loadFormOptions();
    } catch (error) {
      await App.showError(error);
    }
    el('gar-panel').scrollIntoView({ behavior: 'smooth', block: 'start' });
    window.setTimeout(function () {
      const input = el('gar-code');
      if (input) input.focus();
    }, 120);
  }

  function closePanel() {
    el('gar-panel').hidden = true;
    resetForm();
  }

  function warn(title, text) {
    return App.fire({ icon: 'warning', title: title, text: text });
  }

  async function saveClaim() {
    if (local.saving) return;

    const isPreSystem = !!(el('gar-pre-system') && el('gar-pre-system').checked);
    const code = (el('gar-code').value || '').trim();
    if (!code) {
      await warn('Falta el IMEI', 'Escribe o escanea el IMEI o serial del equipo.');
      el('gar-code').focus();
      return;
    }

    const fault = (el('gar-fault').value || '').trim();
    if (fault.length < 3) {
      await warn('Falta la falla', 'Describe la falla reportada por el cliente (mínimo 3 caracteres).');
      el('gar-fault').focus();
      return;
    }

    const customer = (el('gar-customer').value || '').trim();
    if (!customer && (!local.lookup || !local.lookup.customer_name)) {
      await warn('Falta el cliente', 'Escribe el nombre de quien entrega el equipo.');
      el('gar-customer').focus();
      return;
    }

    const repairTypeId = Number(el('gar-repair-type').value || 0) || null;
    if (!repairTypeId) {
      await warn('Falta el tipo de reparación', 'Selecciona el tipo de reparación que hay que hacerle al equipo.');
      el('gar-repair-type').focus();
      return;
    }

    let body = {};
    if (isPreSystem) {
      const brand = (el('gar-brand').value || '').trim();
      const model = (el('gar-model').value || '').trim();
      if (brand.length < 2) {
        await warn('Falta la marca', 'Escribe la marca del equipo (ej. Apple, Samsung).');
        el('gar-brand').focus();
        return;
      }
      if (model.length < 2) {
        await warn('Falta el modelo', 'Escribe el modelo del equipo (ej. iPhone 11).');
        el('gar-model').focus();
        return;
      }

      body = {
        is_pre_system: true,
        imei: code,
        brand: brand,
        model: model,
        color: (el('gar-color').value || '').trim() || null,
        memory_gb: Number(el('gar-memory').value || 0) || null,
        category_id: Number(el('gar-category').value || 0) || null,
        purchase_price: Number(el('gar-purchase-price').value || 0) || 0,
        customer_name: customer,
        reported_fault: fault,
        repair_type_id: repairTypeId,
      };
    } else {
      const data = local.lookup;
      if (!data) {
        await warn('Busca el equipo', 'Escribe el IMEI del equipo y presiona "Buscar" para cargar su venta.');
        el('gar-code').focus();
        return;
      }
      if (data.open_claim) {
        await warn('Reclamo abierto', 'El equipo ya tiene un reclamo en curso. Ciérralo o anúlalo primero.');
        return;
      }
      if (data.status !== 'vendido') {
        await warn('Equipo no vendido', 'La garantía del sistema requiere un equipo vendido. Si fue vendido antes del sistema, marca la opción "Equipo vendido antes del sistema".');
        return;
      }
      if (!data.sale) {
        await warn('Sin venta de origen', 'No hay una venta completada que respalde este equipo en el sistema. Puedes recibirlo marcando "Equipo vendido antes del sistema".');
        return;
      }
      if (data.in_warranty === false && !App.isAdmin()) {
        await warn('Garantía vencida', 'La cobertura terminó. Solo un administrador puede recibir el equipo fuera de vigencia.');
        return;
      }

      body = {
        device_id: data.device_id,
        sale_id: data.sale.id,
        customer_name: customer || data.customer_name || '',
        reported_fault: fault,
        repair_type_id: repairTypeId,
        allow_expired: !!(data.in_warranty === false && el('gar-allow-expired').checked),
      };
    }

    const personId = Number(el('gar-person').value || 0);
    if (personId) body.person_id = personId;
    const notes = (el('gar-notes').value || '').trim();
    if (notes) body.notes = notes;
    body.responsible = el('gar-responsible').value || null;
    const storeId = App.currentStoreId();
    if (storeId) body.store_id = storeId;

    local.saving = true;
    el('btn-save-claim').disabled = true;
    App.loading('Registrando el reclamo…');
    try {
      const claim = await App.api('/api/warranties', { method: 'POST', body: body });
      App.closeLoading();
      closePanel();
      await loadAll();

      const result = await App.fire({
        icon: 'success',
        title: 'Reclamo registrado',
        html:
          '<p><strong>' + escapeHtml(claim.claim_number) + '</strong></p>' +
          '<p class="small muted">' + escapeHtml(claimTitle(claim)) + ' · ' +
            escapeHtml(claim.customer_name) + '</p>' +
          (claim.repair_type_name ? '<p class="small">Reparación: <strong>' + escapeHtml(claim.repair_type_name) + '</strong></p>' : '') +
          '<p class="small muted">El equipo volvió al inventario y quedó como <strong>pendiente de reparación</strong>.</p>',
        showCancelButton: true,
        confirmButtonText: 'Imprimir recibo',
        cancelButtonText: 'Cerrar',
        reverseButtons: true,
      });
      if (result && result.isConfirmed) openTicket(claim, true);
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    } finally {
      local.saving = false;
      el('btn-save-claim').disabled = false;
    }
  }

  // -----------------------------------------------------------------------
  // Detalle y estados
  // -----------------------------------------------------------------------
  function nextStatuses(claim) {
    const map = {
      recibida: ['en_reparacion', 'lista', 'entregado'],
      en_reparacion: ['lista', 'entregado'],
      lista: ['en_reparacion', 'entregado'],
    };
    return map[claim.status] || [];
  }

  function detailHtml(claim) {
    const device = claim.device || {};
    const replacement = claim.replacement || null;
    const rows = [];
    rows.push('<div><span>Radicado</span><strong>' + escapeHtml(claim.claim_number) + '</strong></div>');
    rows.push('<div><span>Estado</span><strong>' + escapeHtml(statusLabel(claim.status)) + '</strong></div>');
    rows.push('<div><span>Recibido</span><strong>' + escapeHtml(App.formatDateTime(claim.received_at)) + '</strong></div>');
    rows.push('<div><span>Cliente</span><strong>' + escapeHtml(claim.customer_name) + '</strong></div>');
    rows.push('<div><span>Venta origen</span><strong>' + escapeHtml(claim.sale_receipt_number || '—') + '</strong></div>');
    rows.push('<div><span>Cobertura</span><strong>' + (claim.warranty_days || 0) + ' días · ' + escapeHtml(dateText(claim.warranty_expires_on)) + '</strong></div>');
    if (claim.credit_value !== null && claim.credit_value !== undefined) {
      rows.push('<div><span>Valor recibido</span><strong>' + money(claim.credit_value) + '</strong></div>');
      rows.push('<div><span>Valor entregado</span><strong>' + money(claim.exchange_value) + '</strong></div>');
    }
    rows.push('<div><span>Diferencia</span><strong>' + money(claim.difference || 0) + '</strong></div>');
    if (claim.payment_method) {
      rows.push('<div><span>Forma de pago</span><strong>' + escapeHtml(App.paymentLabel(claim.payment_method)) + '</strong></div>');
    }
    if (Number(claim.charge_amount) > 0) {
      rows.push('<div><span>Cobrado al cliente</span><strong>' + money(claim.charge_amount) + ' · ' +
        escapeHtml(App.paymentLabel(claim.charge_payment_method)) + '</strong></div>');
    }
    rows.push('<div><span>Responde por el daño</span><strong>' + responsibleLabel(claim.responsible) + '</strong></div>');
    if (Number(claim.local_cost) > 0) {
      rows.push('<div><span>Pagó el local</span><strong>' + money(claim.local_cost) + ' · ' +
        (claim.local_cost_source === 'caja' ? 'Caja del día' : 'Plante') + '</strong></div>');
    }
    rows.push('<div><span>Registró</span><strong>' + escapeHtml(claim.created_by_name || '—') + '</strong></div>');

    const statuses = nextStatuses(claim);
    const statusField = statuses.length
      ? '<div class="form-group mt-2">' +
          '<label for="gar-detail-status">Cambiar estado</label>' +
          '<select id="gar-detail-status">' +
            '<option value="">Sin cambio</option>' +
            statuses.map(function (value) {
              return '<option value="' + value + '">' + escapeHtml(statusLabel(value)) + '</option>';
            }).join('') +
          '</select>' +
        '</div>' +
        '<div class="form-group">' +
          '<label for="gar-detail-notes">Nota del cambio</label>' +
          '<input type="text" id="gar-detail-notes" maxlength="2000" placeholder="Opcional">' +
        '</div>'
      : '';

    return (
      '<div class="debt-detail">' +
        '<div class="debt-detail-object">' +
          '<span class="eyebrow">' + escapeHtml([claim.device_serial_label, device.imei].filter(Boolean).join(' ')) + '</span>' +
          '<strong>' + escapeHtml(claimTitle(claim)) + '</strong>' +
          '<p>Falla reportada: ' + escapeHtml(claim.reported_fault) + '</p>' +
          (replacement
            ? '<p class="muted small">Entregado en cambio: ' + escapeHtml(replacement.title || '') +
              ' · ' + escapeHtml(replacement.imei || '') + '</p>'
            : '') +
        '</div>' +
        '<div class="debt-detail-grid">' + rows.join('') + '</div>' +
        (claim.notes
          ? '<div class="gar-detail-block"><span>Notas</span>' + escapeHtml(claim.notes) + '</div>'
          : '') +
        (Number(claim.charge_amount) > 0
          ? '<div class="gar-detail-block"><span>Motivo del cobro</span>' + escapeHtml(claim.charge_reason) + '</div>'
          : '') +
        statusField +
        '<div class="page-actions mt-2">' +
          (claim.status !== 'anulado'
            ? '<button class="btn btn-ghost btn-sm" type="button" id="gar-detail-responsible">Quién responde por el daño</button>'
            : '') +
          (Number(claim.charge_amount) > 0 && App.can('sales_cancel')
            ? '<button class="btn btn-ghost btn-sm" type="button" id="gar-detail-void-charge">Anular cobro</button>'
            : '') +
          (Number(claim.local_cost) > 0 && App.can('sales_cancel')
            ? '<button class="btn btn-ghost btn-sm" type="button" id="gar-detail-void-cost">Anular costo del local</button>'
            : '') +
        '</div>' +
        (isOpen(claim)
          ? '<div class="row-between mt-2">' +
              '<button class="btn btn-ghost btn-sm" type="button" id="gar-detail-exchange">Cambiar por equipo del inventario</button>' +
              '<button class="btn btn-danger btn-sm" type="button" id="gar-detail-cancel">Anular reclamo</button>' +
            '</div>'
          : '') +
      '</div>'
    );
  }

  /* `draft` trae lo que ya se había escrito si el cambio no se pudo guardar. */
  async function viewClaim(claim, draft) {
    try {
      const detail = await App.api('/api/warranties/' + claim.id);
      const statuses = nextStatuses(detail);
      const result = await App.fire({
        title: 'Reclamo ' + detail.claim_number,
        html: detailHtml(detail),
        width: 780,
        showCancelButton: true,
        cancelButtonText: 'Cerrar',
        showConfirmButton: statuses.length > 0,
        confirmButtonText: 'Aplicar cambio',
        reverseButtons: true,
        focusConfirm: false,
        didOpen: function () {
          if (draft) {
            const select = document.getElementById('gar-detail-status');
            const notes = document.getElementById('gar-detail-notes');
            if (select) select.value = draft.status;
            if (notes) notes.value = draft.notes;
          }
          const exchange = document.getElementById('gar-detail-exchange');
          if (exchange) {
            exchange.addEventListener('click', function () {
              window.Swal.close();
              exchangeClaim(detail);
            });
          }
          const responsible = document.getElementById('gar-detail-responsible');
          if (responsible) {
            responsible.addEventListener('click', function () {
              window.Swal.close();
              setResponsible(detail).catch(App.showError);
            });
          }
          const voidCost = document.getElementById('gar-detail-void-cost');
          if (voidCost) {
            voidCost.addEventListener('click', function () {
              window.Swal.close();
              voidLocalCost(detail).catch(App.showError);
            });
          }
          const voidButton = document.getElementById('gar-detail-void-charge');
          if (voidButton) {
            voidButton.addEventListener('click', function () {
              window.Swal.close();
              voidCharge(detail).catch(App.showError);
            });
          }
          const cancel = document.getElementById('gar-detail-cancel');
          if (cancel) {
            cancel.addEventListener('click', function () {
              window.Swal.close();
              cancelClaim(detail);
            });
          }
        },
        preConfirm: function () {
          const select = document.getElementById('gar-detail-status');
          const notes = document.getElementById('gar-detail-notes');
          return {
            status: select ? select.value : '',
            notes: notes ? notes.value.trim() : '',
          };
        },
      });
      if (result && result.isConfirmed && result.value && result.value.status) {
        const applied = await applyStatus(detail, result.value.status, result.value.notes);
        if (!applied) await viewClaim(claim, result.value);
      }
    } catch (error) {
      await App.showError(error);
    }
  }

  function responsibleHtml(claim) {
    const charged = Number(claim.charge_amount) > 0;
    const paid = Number(claim.local_cost) > 0;
    return [
      '<div class="form-group">',
      '  <label for="gar-resp">Responde por el daño</label>',
      '  <select id="gar-resp">',
      RESPONSIBLES.map(function (item) {
        return '<option value="' + item[0] + '"' + (item[0] === (claim.responsible || '') ? ' selected' : '') + '>' +
          item[1] + '</option>';
      }).join(''),
      '  </select>',
      '</div>',
      '<div id="gar-resp-client" hidden>',
      '  <h3 class="mt-2">Cobro al cliente</h3>',
      charged
        ? '<p class="small">Ya se cobraron ' + money(claim.charge_amount) + '.</p>'
        : [
          '<p class="small muted">Entra a la caja de hoy. Déjalo vacío si todavía no sabes el valor.</p>',
          '<div class="form-grid">',
          '  <div class="form-group">',
          '    <label for="gar-charge-amount">Valor a cobrar</label>',
          '    <input type="number" id="gar-charge-amount" min="0" step="any" inputmode="decimal">',
          '  </div>',
          window.PaymentFields.html('gar-charge'),
          '  <div class="form-group span-2">',
          '    <label for="gar-charge-reason">Motivo</label>',
          '    <input type="text" id="gar-charge-reason" maxlength="300" placeholder="Ej. Pantalla rota por un golpe">',
          '  </div>',
          '</div>',
        ].join(''),
      '</div>',
      '<div id="gar-resp-local" hidden>',
      '  <h3 class="mt-2">Costo para el local</h3>',
      paid
        ? '<p class="small">Ya se registraron ' + money(claim.local_cost) + '.</p>'
        : [
          '<div class="form-group">',
          '  <label for="gar-cost-amount">Costo del arreglo</label>',
          '  <input type="number" id="gar-cost-amount" min="0" step="any" inputmode="decimal">',
          '  <p class="form-hint">Déjalo vacío si todavía no lo sabes o si lo vas a registrar en Mantenimientos.</p>',
          '</div>',
          '<label class="switch-row">',
          '  <input type="checkbox" id="gar-cost-cash" role="switch">',
          '  <span>Descontar de la caja del día</span>',
          '</label>',
          '<p class="form-hint">Apagado, el costo se descuenta del plante.</p>',
        ].join(''),
      '</div>',
    ].join('');
  }

  async function setResponsible(claim) {
    const canCharge = !(Number(claim.charge_amount) > 0);
    const canPay = !(Number(claim.local_cost) > 0);
    const result = await App.formFire({
      title: 'Quién responde por el daño',
      html: responsibleHtml(claim),
      showCancelButton: true,
      confirmButtonText: 'Guardar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        function refresh() {
          const value = el('gar-resp').value;
          el('gar-resp-client').hidden = value !== 'cliente' && value !== 'compartido';
          el('gar-resp-local').hidden = value !== 'local' && value !== 'compartido';
        }
        if (canCharge) window.PaymentFields.bind('gar-charge');
        el('gar-resp').addEventListener('change', refresh);
        refresh();
      },
      preConfirm: function () {
        const body = { responsible: el('gar-resp').value || null };
        let message = '';
        if (canCharge && !el('gar-resp-client').hidden) {
          const amount = Number(el('gar-charge-amount').value || 0);
          const reason = el('gar-charge-reason').value.trim();
          if (amount < 0) message = 'El valor a cobrar no puede ser negativo.';
          if (amount > 0) {
            const payment = window.PaymentFields.read('gar-charge', amount);
            message = reason.length < 3 ? 'Escribe el motivo del cobro.' : payment.error || '';
            body.charge = Object.assign({ amount: amount, reason: reason }, payment);
          }
        }
        if (canPay && !el('gar-resp-local').hidden) {
          const cost = Number(el('gar-cost-amount').value || 0);
          if (cost < 0) message = message || 'El costo no puede ser negativo.';
          if (cost > 0) {
            body.local_cost = { amount: cost, cost_source: el('gar-cost-cash').checked ? 'caja' : 'plante' };
          }
        }
        if (message) {
          window.Swal.showValidationMessage(message);
          return false;
        }
        return body;
      },
    }, function (value) {
      return App.api('/api/warranties/' + claim.id + '/responsible', { method: 'POST', body: value });
    });
    if (!result.isConfirmed) return;
    try {
      const updated = result.saved;
      await loadAll();
      const lines = [];
      if (result.value.charge) lines.push(money(updated.charge_amount) + ' entraron a la caja de hoy.');
      if (result.value.local_cost) {
        lines.push(money(updated.local_cost) + ' se descontaron de' +
          (updated.local_cost_source === 'caja' ? ' la caja del día.' : 'l plante.'));
      }
      const print = await App.fire({
        icon: 'success',
        title: 'Guardado',
        text: ['Responde: ' + responsibleLabel(updated.responsible) + '.'].concat(lines).join(' '),
        showCancelButton: true,
        confirmButtonText: 'Imprimir recibo',
        cancelButtonText: 'Cerrar',
        reverseButtons: true,
      });
      if (print.isConfirmed) openTicket(updated, true);
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  async function voidLocalCost(claim) {
    const confirmed = await App.confirm({
      title: '¿Anular el costo del local?',
      text: money(claim.local_cost) + ' vuelven a' +
        (claim.local_cost_source === 'caja' ? ' la caja de hoy.' : 'l plante.'),
      confirmText: 'Sí, anular costo',
    });
    if (!confirmed) return;
    App.loading('Anulando costo…');
    await App.api('/api/warranties/' + claim.id + '/local-cost/void', { method: 'POST', body: {} });
    App.closeLoading();
    App.toast('Costo anulado.');
    await loadAll();
  }

  async function voidCharge(claim) {
    const confirmed = await App.confirm({
      title: '¿Anular el cobro?',
      text: money(claim.charge_amount) + ' salen de la caja de hoy.',
      confirmText: 'Sí, anular cobro',
    });
    if (!confirmed) return;
    App.loading('Anulando cobro…');
    await App.api('/api/warranties/' + claim.id + '/charge/void', { method: 'POST', body: {} });
    App.closeLoading();
    App.toast('Cobro anulado.');
    await loadAll();
  }

  async function applyStatus(claim, status, notes) {
    if (status === 'entregado') {
      const confirmed = await App.confirm({
        title: '¿Entregar el equipo?',
        text: (owesCharge(claim) ? 'OJO: el cliente responde por el daño y todavía no se le ha cobrado. ' : '') +
          'Cierra el reclamo y devuelve el equipo al cliente. Quedará registrado como vendido.',
        confirmText: 'Sí, entregar',
        cancelText: 'Cancelar',
        icon: 'warning',
      });
      if (!confirmed) return false;
    }
    App.loading('Actualizando el reclamo…');
    try {
      const body = { status: status };
      if (notes) body.notes = notes;
      await App.api('/api/warranties/' + claim.id + '/status', { method: 'POST', body: body });
      App.closeLoading();
      App.toast('Reclamo actualizado.');
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
      return false;
    }
    await loadAll().catch(App.showError);
    return true;
  }

  async function advanceClaim(claim) {
    const step = ADVANCE[claim.status];
    if (!step) return;
    await applyStatus(claim, step.status, '');
  }

  async function cancelClaim(claim) {
    const result = await App.formFire({
      title: 'Anular reclamo ' + claim.claim_number,
      html:
        '<p class="small muted">El equipo vuelve a estar vendido y se quita la marca de reparación pendiente.</p>' +
        '<div class="form-group">' +
          '<label for="gar-cancel-reason">Motivo de la anulación</label>' +
          '<input type="text" id="gar-cancel-reason" maxlength="300" placeholder="Ej. El cliente desistió del reclamo">' +
        '</div>',
      showCancelButton: true,
      confirmButtonText: 'Anular reclamo',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const input = document.getElementById('gar-cancel-reason');
        if (input) input.focus();
      },
      preConfirm: function () {
        const reason = document.getElementById('gar-cancel-reason').value.trim();
        if (reason.length < 3) {
          window.Swal.showValidationMessage('Escribe el motivo de la anulación.');
          return false;
        }
        return reason;
      },
    }, function (value) {
      return App.api('/api/warranties/' + claim.id + '/cancel', {
        method: 'POST',
        body: { reason: value },
      });
    });
    if (!result || !result.isConfirmed) return;

    try {
      App.toast('Reclamo anulado.');
      await loadAll();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Cambio por equipo del inventario
  // -----------------------------------------------------------------------
  function optionLabel(option) {
    const parts = [option.title || 'Equipo'];
    if (option.imei) parts.push(option.serial_label + ' ' + option.imei);
    if (option.purchase_price !== null && option.purchase_price !== undefined) {
      parts.push('costo ' + money(option.purchase_price));
    }
    return parts.join(' · ');
  }

  function exchangeHtml(options, claim) {
    const received = claim.device || {};
    const initCredit = Math.round(Number(claim.credit_value || received.purchase_price || 0));

    return (
      '<div class="debt-detail-object" style="margin-bottom: 12px; text-align: left; background: rgba(255,255,255,0.03); padding: 10px; border-radius: 8px;">' +
        '<span class="eyebrow" style="color: #bbb;">Equipo que entrega el cliente:</span><br>' +
        '<strong style="font-size: 15px;">' + escapeHtml(claimTitle(claim)) + '</strong>' +
        '<div class="small mono muted">' + escapeHtml([claim.device_serial_label, received.imei].filter(Boolean).join(' ')) + '</div>' +
        (claim.repair_type_name ? '<p class="small" style="margin: 4px 0 0;">Reparación: <strong>' + escapeHtml(claim.repair_type_name) + '</strong></p>' : '') +
        '<p class="muted small" style="margin: 2px 0 0;">Falla: ' + escapeHtml(claim.reported_fault || '—') + '</p>' +
      '</div>' +
      '<p class="small muted" style="text-align: left; margin-bottom: 10px;">' +
        'El equipo recibido vuelve al inventario y entra como <strong>pendiente de reparación</strong>. ' +
        'El equipo entregado sale del inventario como <strong>vendido</strong>.' +
      '</p>' +
      '<div class="form-group" style="text-align: left; margin-bottom: 12px;">' +
        '<label for="gar-x-credit"><strong>Valor reconocido por el equipo recibido ($)</strong></label>' +
        '<input type="number" id="gar-x-credit" min="0" step="1" inputmode="numeric" value="' + initCredit + '">' +
        '<span class="form-hint">Costo o valor tomado por el equipo en garantía (para mano a mano o deducir).</span>' +
      '</div>' +
      '<div class="form-group" style="text-align: left;">' +
        '<label for="gar-x-device"><strong>Equipo del inventario a entregar</strong></label>' +
        '<select id="gar-x-device">' +
          '<option value="">Selecciona un equipo</option>' +
          options.map(function (option) {
            return '<option value="' + option.id + '" data-price="' + Number(option.purchase_price || 0) + '">' +
              escapeHtml(optionLabel(option)) + '</option>';
          }).join('') +
        '</select>' +
      '</div>' +
      '<div id="gar-x-payment" hidden>' +
        '<div class="form-group" style="text-align: left;">' +
          '<label for="gar-x-method">Forma de pago de la diferencia</label>' +
          '<select id="gar-x-method">' +
            '<option value="efectivo">Efectivo</option>' +
            '<option value="transferencia">Transferencia</option>' +
            '<option value="tarjeta">Tarjeta</option>' +
            '<option value="mixto">Mixto</option>' +
          '</select>' +
        '</div>' +
        '<div class="form-group" id="gar-x-mixto" hidden>' +
          '<label>Desglose del pago mixto</label>' +
          '<div class="form-grid">' +
            '<div class="form-group"><label for="gar-x-efectivo">Efectivo</label>' +
              '<input type="number" id="gar-x-efectivo" min="0" step="1" inputmode="numeric" value="0"></div>' +
            '<div class="form-group"><label for="gar-x-transferencia">Transferencia</label>' +
              '<input type="number" id="gar-x-transferencia" min="0" step="1" inputmode="numeric" value="0"></div>' +
            '<div class="form-group"><label for="gar-x-tarjeta">Tarjeta</label>' +
              '<input type="number" id="gar-x-tarjeta" min="0" step="1" inputmode="numeric" value="0"></div>' +
          '</div>' +
        '</div>' +
      '</div>' +
      '<div class="gar-exchange-total" style="margin-top: 10px;">' +
        '<span class="stat-label">A cobrar al cliente</span>' +
        '<strong id="gar-x-difference">$ 0</strong>' +
      '</div>' +
      '<div id="gar-x-even-hint" class="small muted" style="margin-top: 4px; text-align: center;" hidden>' +
        '✅ Cambio cubierto mano a mano por garantía (sin cobro adicional).' +
      '</div>' +
      '<div class="form-group mt-2" style="text-align: left;">' +
        '<label for="gar-x-notes">Notas del cambio</label>' +
        '<input type="text" id="gar-x-notes" maxlength="2000" placeholder="Observaciones de la entrega">' +
      '</div>'
    );
  }

  function bindExchangeDialog(claim) {
    const select = document.getElementById('gar-x-device');
    const creditInput = document.getElementById('gar-x-credit');
    const payment = document.getElementById('gar-x-payment');
    const method = document.getElementById('gar-x-method');
    const mixto = document.getElementById('gar-x-mixto');
    const total = document.getElementById('gar-x-difference');
    const evenHint = document.getElementById('gar-x-even-hint');

    function refresh() {
      const option = select.options[select.selectedIndex];
      const replacementPrice = option && option.value ? Number(option.getAttribute('data-price') || 0) : 0;
      const creditVal = Math.max(0, Number(creditInput ? creditInput.value : 0) || 0);
      const difference = option && option.value ? Math.max(0, replacementPrice - creditVal) : 0;

      total.textContent = App.formatMoney(difference);
      const hasDifference = difference > 0;
      payment.hidden = !hasDifference;
      if (evenHint) evenHint.hidden = !(option && option.value && difference === 0);

      if (hasDifference) {
        fillMixto(difference);
      }
      mixto.hidden = !(hasDifference && method.value === 'mixto');
    }

    function fillMixto(difference) {
      if (method.value !== 'mixto') return;
      const efectivo = document.getElementById('gar-x-efectivo');
      const parts = [efectivo, document.getElementById('gar-x-transferencia'), document.getElementById('gar-x-tarjeta')];
      const current = parts.reduce(function (sum, input) {
        return sum + Math.round(Number(input.value || 0));
      }, 0);
      if (current !== Math.round(difference)) {
        parts[0].value = String(Math.round(difference));
        parts[1].value = '0';
        parts[2].value = '0';
      }
    }

    select.addEventListener('change', refresh);
    if (creditInput) creditInput.addEventListener('input', refresh);
    method.addEventListener('change', function () {
      const option = select.options[select.selectedIndex];
      const replacementPrice = option && option.value ? Number(option.getAttribute('data-price') || 0) : 0;
      const creditVal = Math.max(0, Number(creditInput ? creditInput.value : 0) || 0);
      const difference = option && option.value ? Math.max(0, replacementPrice - creditVal) : 0;
      if (difference > 0) fillMixto(difference);
      mixto.hidden = !(difference > 0 && method.value === 'mixto');
    });

    ['gar-x-efectivo', 'gar-x-transferencia', 'gar-x-tarjeta'].forEach(function (id) {
      const input = document.getElementById(id);
      if (input) input.addEventListener('input', function () {
        const option = select.options[select.selectedIndex];
        const replacementPrice = option && option.value ? Number(option.getAttribute('data-price') || 0) : 0;
        const creditVal = Math.max(0, Number(creditInput ? creditInput.value : 0) || 0);
        const difference = option && option.value ? Math.max(0, replacementPrice - creditVal) : 0;
        const sum = Math.round(
          Number(document.getElementById('gar-x-efectivo').value || 0) +
          Number(document.getElementById('gar-x-transferencia').value || 0) +
          Number(document.getElementById('gar-x-tarjeta').value || 0)
        );
        total.classList.toggle('is-bad', sum !== Math.round(difference));
      });
    });
    refresh();
  }

  function readExchange(claim) {
    const select = document.getElementById('gar-x-device');
    const option = select.options[select.selectedIndex];
    if (!option || !option.value) {
      window.Swal.showValidationMessage('Selecciona el equipo del inventario que entregas.');
      return false;
    }
    const creditInput = document.getElementById('gar-x-credit');
    const creditVal = Math.max(0, Number(creditInput ? creditInput.value : 0) || 0);
    const replacementPrice = Number(option.getAttribute('data-price') || 0);
    const difference = Math.max(0, replacementPrice - creditVal);

    const body = {
      replacement_device_id: Number(option.value),
      credit_value: creditVal,
      notes: document.getElementById('gar-x-notes').value.trim() || null,
    };

    if (difference > 0) {
      const method = document.getElementById('gar-x-method').value;
      body.payment_method = method;
      if (method === 'mixto') {
        const parts = {
          efectivo: Math.round(Number(document.getElementById('gar-x-efectivo').value || 0)),
          transferencia: Math.round(Number(document.getElementById('gar-x-transferencia').value || 0)),
          tarjeta: Math.round(Number(document.getElementById('gar-x-tarjeta').value || 0)),
        };
        const used = Object.keys(parts).filter(function (key) {
          return parts[key] > 0;
        });
        if (used.length < 2) {
          window.Swal.showValidationMessage('El pago mixto necesita al menos dos métodos con valor.');
          return false;
        }
        const sum = used.reduce(function (total, key) {
          return total + parts[key];
        }, 0);
        if (sum !== Math.round(difference)) {
          window.Swal.showValidationMessage('El desglose debe sumar exactamente ' + App.formatMoney(difference) + '.');
          return false;
        }
        body.payment_breakdown = parts;
      }
    }
    return body;
  }

  async function exchangeClaim(claim) {
    let options;
    App.loading('Buscando equipos disponibles…');
    try {
      options = await App.api('/api/warranties/' + claim.id + '/replacement-options');
      App.closeLoading();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
      return;
    }

    if (!options || !options.length) {
      await App.fire({
        icon: 'info',
        title: 'Sin equipos disponibles',
        text: 'No hay equipos en stock, sin reparación pendiente y con costo definido para cambiar en esta tienda.',
      });
      return;
    }

    const result = await App.formFire({
      title: 'Cambiar por equipo del inventario',
      html: exchangeHtml(options, claim),
      width: 720,
      showCancelButton: true,
      confirmButtonText: 'Registrar cambio',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        bindExchangeDialog(claim);
      },
      preConfirm: function () {
        return readExchange(claim);
      },
    }, function (value) {
      return App.api('/api/warranties/' + claim.id + '/exchange', {
        method: 'POST',
        body: value,
      });
    });
    if (!result || !result.isConfirmed) return;

    try {
      const updated = result.saved;
      App.toast('Cambio registrado con éxito.');
      await loadAll();
      const ask = await App.fire({
        icon: 'success',
        title: 'Equipo cambiado',
        html:
          '<p><strong>' + escapeHtml(updated.claim_number) + '</strong></p>' +
          '<p class="small muted">El entregado queda registrado como <strong>vendido</strong> y el recibido vuelve al inventario como <strong>pendiente de reparación</strong>.</p>' +
          (Number(updated.difference || 0) > 0
            ? '<p class="small muted">Diferencia cobrada en caja: <strong>' + money(updated.difference) + '</strong></p>'
            : '<p class="small muted">Cambio mano a mano cubierto al 100% por garantía ($0 cobrado).</p>'),
        showCancelButton: true,
        confirmButtonText: 'Imprimir recibo',
        cancelButtonText: 'Cerrar',
        reverseButtons: true,
      });
      if (ask && ask.isConfirmed) openTicket(updated, true);
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Eventos
  // -----------------------------------------------------------------------
  function bindEvents() {
    el('btn-gar-refresh').addEventListener('click', function () {
      loadAll().catch(App.showError);
    });
    el('btn-new-claim').addEventListener('click', function () {
      openPanel().catch(App.showError);
    });
    el('btn-cancel-claim').addEventListener('click', closePanel);
    el('btn-cancel-claim-top').addEventListener('click', closePanel);
    el('btn-save-claim').addEventListener('click', function () {
      saveClaim().catch(App.showError);
    });
    el('btn-gar-lookup').addEventListener('click', function () {
      doLookup().catch(App.showError);
    });

    function openWarrantyCam() {
      App.openCameraScanner(function (code) {
        el('gar-code').value = code;
        doLookup().catch(App.showError);
      }, {
        title: 'Garantías · Escanear IMEI o código',
        targetInput: '#gar-code'
      }).catch(function (err) {
        console.warn('Camera scanner:', err);
      });
    }
    const garCamBtn = el('btn-gar-cam');
    if (garCamBtn) garCamBtn.addEventListener('click', openWarrantyCam);
    const garCamIconBtn = el('btn-gar-cam-icon');
    if (garCamIconBtn) garCamIconBtn.addEventListener('click', openWarrantyCam);

    App.attachScanner('#gar-code', function () {
      doLookup().catch(App.showError);
    }, { clear: false });

    el('gar-person').addEventListener('change', function () {
      const person = local.people.find(function (item) {
        return String(item.id) === el('gar-person').value;
      });
      if (person) el('gar-customer').value = person.full_name;
    });

    el('gar-search').addEventListener('input', App.debounce(function () {
      loadClaims().catch(App.showError);
    }, 300));
    el('gar-status').addEventListener('change', function () {
      loadClaims().catch(App.showError);
    });

    el('gar-list').addEventListener('click', function (event) {
      const button = event.target.closest('[data-action]');
      if (!button) return;
      const claim = findClaim(button.getAttribute('data-id'));
      if (!claim) return;
      const action = button.getAttribute('data-action');
      if (action === 'detail') {
        viewClaim(claim).catch(App.showError);
      } else if (action === 'ticket') {
        openTicket(claim, false);
      } else if (action === 'exchange') {
        exchangeClaim(claim).catch(App.showError);
      } else if (action === 'advance') {
        advanceClaim(claim).catch(App.showError);
      }
    });

    const preSystemBox = el('gar-pre-system');
    if (preSystemBox) {
      preSystemBox.addEventListener('change', function () {
        togglePreSystemFields(this.checked);
      });
    }
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('warranties'))) return;

    bindEvents();
    try {
      await App.initStorePicker('page-store', function () {
        local.formLoaded = false;
        loadAll().catch(App.showError);
      });
      await loadAll();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
