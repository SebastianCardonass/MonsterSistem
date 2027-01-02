/* Préstamos entre tiendas y a personas */
(function (window, document) {
  'use strict';

  const App = window.App;
  const MARGIN_STEPS = [0, 10000, 20000, 50000, 100000];
  const local = {
    loans: [],
    options: null,
    loading: false,
    draft: null,
  };

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const node = el(id);
    if (node) node.textContent = value;
  }

  /* Pesos colombianos: sin centavos. Evita que la resta de precio y costo
     arrastre ruido de coma flotante a los campos (349999,81999999995). */
  function toPesos(value) {
    const number = Number(value);
    return Number.isFinite(number) ? Math.round(number) : 0;
  }

  function storeId() {
    return App.currentStoreId();
  }

  function canManage() {
    return App.can('loans');
  }

  function userStoreId() {
    return App.state.user ? App.state.user.store_id : null;
  }

  function canConfirm(loan) {
    if (!canManage() || loan.status !== 'pendiente_recepcion') return false;
    return App.isSuper() || Number(userStoreId()) === Number(loan.destination_store_id);
  }

  function canReturn(loan) {
    if (!canManage() || loan.status !== 'abierto') return false;
    if (App.isSuper()) return true;
    return Number(userStoreId()) === Number(loan.origin_store_id) ||
      Number(userStoreId()) === Number(loan.destination_store_id);
  }

  function canCancel(loan) {
    return canManage() && loan.status === 'pendiente_recepcion';
  }

  function canPay(loan) {
    return canManage() && loan.loan_type === 'persona' && loan.status === 'abierto';
  }

  function canSeeCosts() {
    const role = App.state.user ? App.state.user.role : null;
    return role === 'superadministrador' || role === 'administrador';
  }

  function buildQuery() {
    const params = [];
    if (storeId()) params.push('store_id=' + encodeURIComponent(storeId()));
    const search = (el('loan-search').value || '').trim();
    if (search) params.push('search=' + encodeURIComponent(search));
    const status = el('loan-status').value;
    if (status) params.push('status=' + encodeURIComponent(status));
    const type = el('loan-type').value;
    if (type) params.push('loan_type=' + encodeURIComponent(type));
    if (el('loan-overdue').value === 'true') params.push('overdue=true');
    return '/api/loans' + (params.length ? '?' + params.join('&') : '');
  }

  function statusBadge(loan) {
    let css = 'badge-info';
    if (loan.status === 'pendiente_recepcion') css = 'badge-warning';
    else if (loan.status === 'pagado') css = 'badge-active';
    else if (loan.status === 'devuelto') css = 'badge-info';
    else if (loan.status === 'cancelado' || loan.status === 'vendido') css = 'badge-inactive';
    const badge = '<span class="badge ' + css + '">' +
      App.escapeHtml(App.loanStatusLabel(loan.status)) + '</span>';
    return loan.overdue ? badge + ' <span class="badge badge-danger">Vencido</span>' : badge;
  }

  function destinationText(loan) {
    if (loan.loan_type === 'entre_tiendas') {
      return '<strong>' + App.escapeHtml(loan.destination_store_name || '—') + '</strong>' +
        '<br><span class="cell-muted">' + App.escapeHtml(loan.origin_store_name || '') + ' → ' +
        App.escapeHtml(loan.destination_store_name || '') + '</span>';
    }
    const person = loan.person;
    return '<strong>' + App.escapeHtml(person ? person.full_name : 'Persona eliminada') + '</strong>' +
      (person ? '<br><span class="cell-muted">' + App.escapeHtml(person.document_number) + '</span>' : '');
  }

  function countLabel(count, singular, plural) {
    return Number(count) + ' ' + (Number(count) === 1 ? singular : plural);
  }

  function itemsText(loan) {
    const parts = [];
    if (loan.device_count) parts.push(countLabel(loan.device_count, 'equipo', 'equipos'));
    if (loan.product_count) parts.push(countLabel(loan.product_count, 'producto', 'productos'));
    return parts.length ? parts.join(' · ') : 'Sin ítems';
  }

  function renderStats() {
    const open = local.loans.filter(function (loan) { return loan.status === 'abierto'; });
    const overdue = local.loans.filter(function (loan) { return loan.overdue; });
    const paid = local.loans.filter(function (loan) { return loan.status === 'pagado'; });
    const pendingTotal = open.reduce(function (acc, loan) {
      return acc + (loan.loan_type === 'persona' ? Number(loan.total || 0) : 0);
    }, 0);
    setText('stat-loans-open', String(open.length));
    setText('stat-loans-overdue', String(overdue.length));
    setText('stat-loans-collect', App.formatMoney(pendingTotal));
    setText('stat-loans-paid', String(paid.length));
    setText('loans-count', local.loans.length + (local.loans.length === 1 ? ' préstamo' : ' préstamos'));
  }

  function renderLoans() {
    const tbody = el('loans-tbody');
    if (!tbody) return;
    renderStats();
    if (!local.loans.length) {
      tbody.innerHTML = '<tr><td colspan="9" class="empty-state"><strong>Sin préstamos</strong>Ajusta los filtros o registra un préstamo nuevo.</td></tr>';
      return;
    }
    tbody.innerHTML = local.loans.map(function (loan) {
      const actions = [
        '<button class="btn btn-ghost btn-sm" type="button" data-action="view" data-id="' + loan.id + '">Ver</button>',
      ];
      if (canConfirm(loan)) {
        actions.push('<button class="btn btn-primary btn-sm" type="button" data-action="confirm" data-id="' + loan.id + '">Recibir</button>');
      }
      if (canPay(loan)) {
        actions.push('<button class="btn btn-primary btn-sm" type="button" data-action="pay" data-id="' + loan.id + '">Cobrar</button>');
      }
      if (canReturn(loan)) {
        actions.push('<button class="btn btn-ghost btn-sm" type="button" data-action="return" data-id="' + loan.id + '">Devolver</button>');
      }
      if (canCancel(loan)) {
        actions.push('<button class="btn btn-danger btn-sm" type="button" data-action="cancel" data-id="' + loan.id + '">Cancelar</button>');
      }
      const isPerson = loan.loan_type === 'persona';
      const dueCell = isPerson && loan.due_date
        ? App.escapeHtml(App.formatDateTime(loan.due_date))
        : '—';
      const totalCell = isPerson ? App.formatMoney(loan.total) : '—';
      return [
        '<tr>',
        '<td><strong>' + App.escapeHtml(App.loanTypeLabel(loan.loan_type)) + '</strong>' +
          '<br><span class="cell-muted">#' + loan.id + '</span></td>',
        '<td>' + destinationText(loan) + '</td>',
        '<td class="text-right">' + App.escapeHtml(itemsText(loan)) + '</td>',
        '<td class="cell-nowrap">' + App.escapeHtml(App.formatDateTime(loan.loan_date)) + '</td>',
        '<td class="cell-nowrap">' + dueCell + '</td>',
        '<td class="text-right">' + App.escapeHtml(totalCell) + '</td>',
        '<td>' + statusBadge(loan) + '</td>',
        '<td>' + App.escapeHtml(loan.origin_store_name || '—') + '</td>',
        '<td><div class="table-actions">' + actions.join('') + '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function loadLoans() {
    if (local.loading) return;
    local.loading = true;
    try {
      local.loans = await App.api(buildQuery());
      renderLoans();
    } catch (error) {
      await App.showError(error);
    } finally {
      local.loading = false;
    }
  }

  // -----------------------------------------------------------------------
  // Detalle
  // -----------------------------------------------------------------------
  function detailRow(label, value) {
    return '<div class="row-between"><span class="muted small">' + App.escapeHtml(label) +
      '</span><strong>' + value + '</strong></div>';
  }

  function eventsTimeline(events) {
    if (!events || !events.length) return '<p class="muted small">Sin eventos registrados.</p>';
    return '<div class="timeline">' + events.map(function (event) {
      return '<div class="timeline-item">' +
        '<span class="timeline-date">' + App.escapeHtml(App.formatDateTime(event.created_at)) + '</span>' +
        '<strong>' + App.escapeHtml(App.eventLabel(event.event_type)) + '</strong>' +
        '<p>' + App.escapeHtml(event.description || '') + '</p>' +
        '</div>';
    }).join('') + '</div>';
  }

  function itemsTable(items) {
    if (!items || !items.length) return '<p class="muted small">Sin ítems.</p>';
    const showCost = canSeeCosts();
    return '<div class="table-wrap"><table><thead><tr>' +
      '<th>Ítem</th><th>Tipo</th><th class="text-right">Precio</th>' +
      (showCost ? '<th class="text-right">Costo</th>' : '') +
      '<th class="text-right">Cantidad</th><th>Estado</th>' +
      '</tr></thead><tbody>' + items.map(function (item) {
        return '<tr>' +
          '<td><strong>' + App.escapeHtml(item.title) + '</strong>' +
            (item.imei ? '<br><span class="cell-muted mono">' + App.escapeHtml(item.imei) + '</span>' : '') +
            (item.sku ? '<br><span class="cell-muted mono">' + App.escapeHtml(item.sku) + '</span>' : '') +
          '</td>' +
          '<td>' + (item.item_type === 'device' ? 'Equipo' : 'Producto') + '</td>' +
          '<td class="text-right">' + App.formatMoney(item.unit_price) + '</td>' +
          (showCost ? '<td class="text-right">' + App.formatMoney(item.unit_cost) + '</td>' : '') +
          '<td class="text-right">' + Number(item.quantity || 0) + '</td>' +
          '<td>' + App.escapeHtml(App.deviceStatusLabel(item.device_status) || '—') + '</td>' +
          '</tr>';
      }).join('') + '</tbody></table></div>';
  }

  function detailHtml(loan) {
    const actions = [];
    if (canConfirm(loan)) {
      actions.push('<button class="btn btn-primary" type="button" data-loan-action="confirm">Confirmar recepción</button>');
    }
    if (canPay(loan)) {
      actions.push('<button class="btn btn-primary" type="button" data-loan-action="pay">Cobrar préstamo</button>');
    }
    if (canReturn(loan)) {
      actions.push('<button class="btn btn-ghost" type="button" data-loan-action="return">Devolver préstamo</button>');
    }
    if (canCancel(loan)) {
      actions.push('<button class="btn btn-danger" type="button" data-loan-action="cancel">Cancelar préstamo</button>');
    }
    const actionBar = actions.length ? '<div class="detail-actions">' + actions.join('') + '</div>' : '';
    const destination = loan.loan_type === 'entre_tiendas'
      ? App.escapeHtml(loan.destination_store_name || '—')
      : App.escapeHtml(loan.person ? loan.person.full_name : '—');
    const personDoc = loan.person ? App.escapeHtml(loan.person.document_number) : '—';
    const isPerson = loan.loan_type === 'persona';
    const receipt = loan.sale_id
      ? '<a href="/ventas/' + loan.sale_id + '/comprobante" target="_blank" rel="noopener">' +
        App.escapeHtml(loan.sale_receipt_number || ('Venta #' + loan.sale_id)) + '</a>'
      : '—';

    return [
      '<div class="stack">',
      '<div class="row-between">',
      '<div><span class="stat-label">Préstamo #' + loan.id + '</span>' +
        '<p class="detail-title">' + App.escapeHtml(App.loanTypeLabel(loan.loan_type)) + '</p>' +
        '<p class="cell-muted">' + destination + '</p></div>',
      '<div class="detail-badges">' + statusBadge(loan) + '</div>',
      '</div>',
      '<div class="detail-grid">',
      detailRow('Origen', App.escapeHtml(loan.origin_store_name || '—')),
      detailRow('Destino', destination),
      detailRow('Documento', personDoc),
      detailRow('Solicitado por', App.escapeHtml(loan.requested_by_name || '—')),
      detailRow('Fecha del préstamo', App.escapeHtml(App.formatDateTime(loan.loan_date))),
      detailRow('Plazo', loan.term_days ? Number(loan.term_days) + ' días' : '—'),
      detailRow('Vence', App.escapeHtml(App.formatDateTime(loan.due_date))),
      detailRow('Total a cobrar', isPerson ? App.formatMoney(loan.total) : '—'),
      detailRow('Días abierto', String(Number(loan.days_open || 0))),
      detailRow('Confirmado por', App.escapeHtml(loan.confirmed_by_name || '—')),
      detailRow('Confirmado el', App.escapeHtml(App.formatDateTime(loan.confirmed_at))),
      detailRow('Pagado el', App.escapeHtml(App.formatDateTime(loan.paid_at))),
      detailRow('Método de pago', App.escapeHtml(loan.payment_method ? App.paymentLabel(loan.payment_method) : '—')),
      detailRow('Comprobante', receipt),
      detailRow('Devuelto el', App.escapeHtml(App.formatDateTime(loan.returned_at))),
      '</div>',
      loan.notes ? '<div><span class="muted small">Notas</span><p>' + App.escapeHtml(loan.notes) + '</p></div>' : '',
      '<div><span class="muted small">Ítems del préstamo</span>' + itemsTable(loan.items) + '</div>',
      '<div><span class="muted small">Historial</span>' + eventsTimeline(loan.events) + '</div>',
      actionBar,
      '</div>',
    ].join('');
  }

  function bindDetailActions(loan) {
    const container = document.querySelector('.swal2-html-container');
    if (!container) return;
    container.addEventListener('click', function (event) {
      const button = event.target.closest('button[data-loan-action]');
      if (!button) return;
      const action = button.getAttribute('data-loan-action');
      window.Swal.close();
      runLoanAction(action, loan);
    });
  }

  async function openDetail(loanId) {
    try {
      const loan = await App.api('/api/loans/' + loanId);
      await App.fire({
        title: 'Préstamo',
        html: detailHtml(loan),
        width: 780,
        showCancelButton: true,
        confirmButtonText: 'Cerrar',
        cancelButtonText: 'Volver',
        reverseButtons: true,
        didOpen: function () { bindDetailActions(loan); },
      });
    } catch (error) {
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Acciones
  // -----------------------------------------------------------------------
  async function runLoanAction(action, loan) {
    let saved = false;
    let path = null;
    let body = null;
    let done = '';

    if (action === 'confirm') {
      const confirmed = await App.confirm({
        icon: 'question',
        title: 'Confirmar recepción',
        text: 'La tienda destino recibirá los ítems y el equipo cambiará de tienda. ¿Confirmas la recepción?',
        confirmText: 'Sí, recibir',
      });
      if (!confirmed) return;
      path = '/api/loans/' + loan.id + '/confirm';
      done = 'Recepción confirmada.';
    } else if (action === 'return') {
      const isPerson = loan.loan_type === 'persona';
      const confirmed = await App.confirm({
        icon: 'question',
        title: 'Devolver préstamo',
        text: isPerson
          ? 'El cliente devuelve los ítems, se cancela la deuda pendiente y vuelven al stock de la tienda de origen. ¿Continuar?'
          : 'Los equipos volverán al stock de la tienda de origen y los productos se repondrán. ¿Continuar?',
        confirmText: 'Sí, devolver',
      });
      if (!confirmed) return;
      path = '/api/loans/' + loan.id + '/return';
      done = 'Préstamo devuelto.';
    } else if (action === 'pay') {
      await openPayModal(loan);
      return;
    } else if (action === 'cancel') {
      const result = await App.formFire({
        icon: 'warning',
        title: 'Cancelar préstamo',
        html: '<p class="small">Solo se pueden cancelar préstamos pendientes de recepción. Los ítems volverán al origen.</p>',
        input: 'textarea',
        inputPlaceholder: 'Motivo de la cancelación (5 a 500 caracteres)',
        inputAttributes: { maxlength: '500', 'aria-label': 'Motivo de la cancelación' },
        showCancelButton: true,
        confirmButtonText: 'Cancelar préstamo',
        cancelButtonText: 'Volver',
        reverseButtons: true,
        focusCancel: true,
        preConfirm: function (value) {
          const reason = String(value || '').trim();
          if (reason.length < 5) {
            window.Swal.showValidationMessage('Escribe un motivo de al menos 5 caracteres.');
            return false;
          }
          return reason;
        },
      }, function (reason) {
        return App.api('/api/loans/' + loan.id + '/cancel', { method: 'POST', body: { reason: reason } });
      });
      if (!result.isConfirmed) return;
      saved = true;
      done = 'Préstamo cancelado.';
    }

    if (!path && !saved) return;
    try {
      if (!saved) {
        App.loading('Actualizando préstamo…');
        await App.api(path, { method: 'POST', body: body });
        App.closeLoading();
      }
      App.toast(done, 'success');
      await loadLoans();
      await openDetail(loan.id);
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Cobro del préstamo (venta a crédito)
  // -----------------------------------------------------------------------
  function paymentOptions() {
    return ['efectivo', 'transferencia', 'tarjeta', 'mixto'].map(function (method) {
      return '<option value="' + method + '">' + App.escapeHtml(App.paymentLabel(method)) + '</option>';
    }).join('');
  }

  async function openPayModal(loan) {
    let detail;
    try {
      detail = await App.api('/api/loans/' + loan.id);
    } catch (error) {
      await App.showError(error);
      return;
    }
    const total = Number(detail.total || 0);
    if (!(total > 0)) {
      await App.fire({
        icon: 'warning',
        title: 'Sin total a cobrar',
        text: 'Este préstamo no tiene un precio registrado. Regístralo antes de cobrar.',
      });
      return;
    }

    const result = await App.formFire({
      title: 'Cobrar préstamo',
      html: [
        '<div class="stack">',
        '<div class="row-between"><span class="stat-label">Total a cobrar</span>' +
          '<strong class="detail-title">' + App.formatMoney(total) + '</strong></div>',
        '<div class="form-group">',
        '  <label for="loan-pay-method">Método de pago</label>',
        '  <select id="loan-pay-method">' + paymentOptions() + '</select>',
        '</div>',
        '<div id="loan-pay-mixed" class="mixed-panel" hidden>',
        '  <p class="form-hint">Reparte el total entre dos o más métodos. La suma debe coincidir.</p>',
        '  <div class="form-grid">',
        '    <div class="form-group"><label for="loan-pay-cash">Efectivo</label>' +
          '<input type="number" id="loan-pay-cash" min="0" step="0.01" value="0" inputmode="decimal"></div>',
        '    <div class="form-group"><label for="loan-pay-transfer">Transferencia</label>' +
          '<input type="number" id="loan-pay-transfer" min="0" step="0.01" value="0" inputmode="decimal"></div>',
        '    <div class="form-group"><label for="loan-pay-card">Tarjeta</label>' +
          '<input type="number" id="loan-pay-card" min="0" step="0.01" value="0" inputmode="decimal"></div>',
        '    <div class="form-group"><span class="stat-label">Suma</span>' +
          '<strong id="loan-pay-sum">' + App.formatMoney(0) + '</strong></div>',
        '  </div>',
        '</div>',
        '<p class="form-hint">Se registrará una venta con comprobante y movimiento de caja. El equipo pasará a vendido.</p>',
        '</div>',
      ].join(''),
      width: 560,
      showCancelButton: true,
      confirmButtonText: 'Registrar pago',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const method = el('loan-pay-method');
        const panel = el('loan-pay-mixed');
        const sumNode = el('loan-pay-sum');
        function updateSum() {
          if (!sumNode) return;
          const sum = ['loan-pay-cash', 'loan-pay-transfer', 'loan-pay-card'].reduce(function (acc, id) {
            const node = el(id);
            return acc + (node ? Number(node.value || 0) : 0);
          }, 0);
          sumNode.textContent = App.formatMoney(sum);
        }
        function sync() {
          if (panel) panel.hidden = method.value !== 'mixto';
          updateSum();
        }
        if (method) method.addEventListener('change', sync);
        ['loan-pay-cash', 'loan-pay-transfer', 'loan-pay-card'].forEach(function (id) {
          const node = el(id);
          if (node) node.addEventListener('input', updateSum);
        });
        sync();
      },
      preConfirm: function () {
        const method = el('loan-pay-method').value;
        const body = { payment_method: method };
        if (method === 'mixto') {
          const parts = {};
          let sum = 0;
          [['efectivo', 'loan-pay-cash'], ['transferencia', 'loan-pay-transfer'], ['tarjeta', 'loan-pay-card']]
            .forEach(function (pair) {
              const node = el(pair[1]);
              const value = Number(node ? node.value || 0 : 0);
              if (value > 0) {
                parts[pair[0]] = value;
                sum += value;
              }
            });
          if (Object.keys(parts).length < 2) {
            window.Swal.showValidationMessage('El pago mixto debe combinar al menos dos métodos.');
            return false;
          }
          if (Math.abs(sum - total) > 0.009) {
            window.Swal.showValidationMessage(
              'El desglose suma ' + App.formatMoney(sum) + ' y debe sumar ' + App.formatMoney(total) + '.'
            );
            return false;
          }
          body.payment_breakdown = parts;
        }
        return body;
      },
    }, function (value) {
      return App.api('/api/loans/' + loan.id + '/pay', {
        method: 'POST',
        body: value,
      });
    });

    if (!result.isConfirmed) return;

    try {
      const paid = result.saved;
      const receiptUrl = paid.sale_id ? '/ventas/' + paid.sale_id + '/comprobante' : null;
      const success = await App.fire({
        icon: 'success',
        title: 'Pago registrado',
        html: '<p class="small">Se generó la venta <strong>' +
          App.escapeHtml(paid.sale_receipt_number || '') + '</strong> por <strong>' +
          App.formatMoney(paid.total) + '</strong>.</p>',
        showCancelButton: !!receiptUrl,
        confirmButtonText: receiptUrl ? 'Imprimir comprobante' : 'Cerrar',
        cancelButtonText: 'Cerrar',
        reverseButtons: true,
      });
      if (success.isConfirmed && receiptUrl) {
        window.open(receiptUrl, '_blank', 'noopener');
      }
      await loadLoans();
      await openDetail(loan.id);
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Nuevo préstamo
  // -----------------------------------------------------------------------
  /* Un equipo cuenta siempre como una unidad; un producto, por su cantidad.
     Antes se multiplicaba todo por item.quantity, que en los equipos venía
     indefinido y dejaba el total en cero. */
  function draftTotal() {
    if (!local.draft) return 0;
    return local.draft.items.reduce(function (acc, item) {
      const quantity = item.type === 'product' ? Number(item.quantity || 0) : 1;
      return acc + toPesos(item.unit_price) * quantity;
    }, 0);
  }

  function renderDraftTotal() {
    const node = el('loan-total-preview');
    if (!node || !local.draft) return;
    if (local.draft.type !== 'persona') {
      node.hidden = true;
      return;
    }
    node.hidden = false;
    node.innerHTML = 'Total a cobrar: <strong>' + App.formatMoney(draftTotal()) + '</strong>';
  }

  /* Refresca la etiqueta de precio y el total sin rehacer los inputs:
     rehacerlos mientras se escribe haría perder el cursor. */
  function syncDraftItem(index) {
    const item = local.draft && local.draft.items[index];
    const container = el('loan-draft-items');
    if (!item || !container) return;
    const card = container.children[index];
    const badge = card ? card.querySelector('.draft-price-head .badge') : null;
    if (badge) badge.textContent = 'Precio: ' + App.formatMoney(item.unit_price);
    renderDraftTotal();
  }

  function draftPricing(item, index) {
    const cost = toPesos(item.cost);
    const price = toPesos(item.unit_price);
    const margin = Math.max(0, price - cost);
    const showCost = canSeeCosts();
    const marginButtons = showCost
      ? MARGIN_STEPS.map(function (step) {
        return '<button class="btn btn-ghost btn-sm margin-btn" type="button" data-margin="' +
          step + '" data-index="' + index + '">' +
          (step === 0 ? '$0' : '+' + App.formatMoney(step)) + '</button>';
      }).join('')
      : '';
    return '<div class="draft-pricing">' +
      '<div class="draft-price-head">' +
      (showCost ? '<span class="cell-muted">Costo: <strong>' + App.formatMoney(cost) + '</strong></span>' : '') +
      '<span class="badge">Precio: ' + App.formatMoney(price) + '</span>' +
      '</div>' +
      (marginButtons ? '<div class="margin-buttons">' + marginButtons + '</div>' : '') +
      '<div class="form-grid">' +
      (showCost
        ? '<div class="form-group"><label>Ganancia sobre costo</label>' +
          '<input type="number" data-margin-input="' + index + '" min="0" step="1000" value="' + margin + '"></div>'
        : '') +
      '<div class="form-group"><label>Precio de venta</label>' +
      '<input type="number" data-price-input="' + index + '" min="0" step="100" value="' + price + '"></div>' +
      '</div>' +
      '</div>';
  }

  function renderDraftItems() {
    const container = el('loan-draft-items');
    if (!container || !local.draft) return;
    if (!local.draft.items.length) {
      container.innerHTML = '<p class="muted small">Aún no has agregado ítems.</p>';
      renderDraftTotal();
      return;
    }
    const isPerson = local.draft.type === 'persona';
    container.innerHTML = local.draft.items.map(function (item, index) {
      return '<div class="draft-item">' +
        '<div class="draft-item-head">' +
        '<div><strong>' + App.escapeHtml(item.title) + '</strong>' +
        '<span class="cell-muted">' + App.escapeHtml(item.meta || '') + '</span></div>' +
        '<div class="row">' +
        (item.type === 'product' ? '<span class="badge">x' + Number(item.quantity) + '</span>' : '') +
        '<button class="btn btn-danger btn-sm" type="button" data-remove-item="' + index + '">Quitar</button>' +
        '</div></div>' +
        (isPerson ? draftPricing(item, index) : '') +
        '</div>';
    }).join('');
    renderDraftTotal();
  }

  function renderSelectedPerson() {
    const card = el('loan-selected-person');
    const searchWrap = el('loan-person-search-wrap');
    const fields = el('loan-person-fields');
    if (!card || !searchWrap || !fields || !local.draft) return;
    if (local.draft.person) {
      card.hidden = false;
      searchWrap.hidden = true;
      fields.hidden = true;
      const person = local.draft.person;
      card.innerHTML = '<div><strong>' + App.escapeHtml(person.full_name) + '</strong>' +
        '<p class="small muted">' + App.escapeHtml(person.document_type + ' ' + person.document_number) +
        (person.phone ? ' · ' + App.escapeHtml(person.phone) : '') + '</p></div>' +
        '<button class="btn btn-ghost btn-sm" type="button" data-change-person>Cambiar</button>';
    } else {
      card.hidden = true;
      searchWrap.hidden = false;
      fields.hidden = false;
      card.innerHTML = '';
    }
  }

  function renderPersonResults(people) {
    const container = el('loan-person-results');
    if (!container) return;
    if (!people.length) {
      container.innerHTML = '<p class="result-empty">Sin coincidencias. Completa los datos para registrar una persona nueva.</p>';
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

  async function searchPeople(term) {
    try {
      const people = await App.api('/api/people?limit=20&store_id=' + (storeId() || '') + (term ? '&search=' + encodeURIComponent(term) : ''));
      renderPersonResults(people);
    } catch (error) {
      if (error.status !== 401) renderPersonResults([]);
    }
  }

  function toggleTypeSections() {
    if (!local.draft) return;
    const typeSelect = el('loan-type-select');
    local.draft.type = typeSelect ? typeSelect.value : 'persona';
    const destinationWrap = el('loan-destination-wrap');
    const personWrap = el('loan-person-wrap');
    const termWrap = el('loan-term-wrap');
    const isCross = local.draft.type === 'entre_tiendas';
    if (destinationWrap) destinationWrap.hidden = !isCross;
    if (personWrap) personWrap.hidden = isCross;
    if (termWrap) termWrap.hidden = isCross;
    if (isCross) {
      local.draft.person = null;
    } else {
      local.draft.destinationId = '';
    }
    renderDraftItems();
  }

  function deviceDraftItem(device) {
    const price = toPesos(device.sale_price || device.price || 0);
    const cost = toPesos(device.cost || 0);
    return {
      type: 'device',
      device_id: device.id,
      quantity: 1,
      title: device.title,
      meta: 'IMEI ' + device.imei + (device.memory_gb ? ' · ' + device.memory_gb + ' GB' : ''),
      cost: cost,
      suggested_price: price,
      unit_price: price || cost,
    };
  }

  function productDraftItem(product, quantity) {
    const price = toPesos(product.price || product.sale_price || 0);
    const cost = toPesos(product.cost || 0);
    return {
      type: 'product',
      catalog_product_id: product.id,
      quantity: quantity,
      title: product.title,
      meta: 'SKU ' + product.sku + ' · stock ' + product.stock,
      cost: cost,
      suggested_price: price,
      unit_price: price || cost,
    };
  }

  function setScanFeedback(message, kind) {
    const node = el('loan-scan-feedback');
    if (!node) return;
    node.textContent = message || '';
    node.className = 'scan-feedback' + (kind ? ' is-' + kind : '');
    node.hidden = !message;
  }

  function pushDeviceDraft(device) {
    if (!local.draft || !device) return 'missing';
    const exists = local.draft.items.some(function (item) {
      return item.type === 'device' && Number(item.device_id) === Number(device.id);
    });
    if (exists) return 'duplicate';
    local.draft.items.push(deviceDraftItem(device));
    renderDraftItems();
    return 'added';
  }

  function addDeviceItem() {
    if (!local.draft || !local.options) return;
    const select = el('loan-device-select');
    if (!select || !select.value) return;
    const device = local.options.devices.find(function (item) {
      return Number(item.id) === Number(select.value);
    });
    const result = pushDeviceDraft(device);
    if (result === 'added') {
      setScanFeedback('Equipo agregado: ' + device.title, 'success');
    } else if (result === 'duplicate') {
      setScanFeedback('Ese equipo ya está en el préstamo.', 'warning');
    }
  }

  function addProductItem() {
    if (!local.draft || !local.options) return;
    const select = el('loan-product-select');
    const qtyInput = el('loan-product-qty');
    if (!select || !select.value) return;
    const product = local.options.products.find(function (item) {
      return Number(item.id) === Number(select.value);
    });
    if (!product) return;
    const quantity = Number(qtyInput ? qtyInput.value : 1);
    if (!Number.isFinite(quantity) || quantity <= 0) {
      setScanFeedback('La cantidad debe ser mayor que cero.', 'warning');
      return;
    }
    if (quantity > Number(product.stock || 0)) {
      setScanFeedback('Solo hay ' + product.stock + ' unidades disponibles.', 'warning');
      return;
    }
    const existing = local.draft.items.find(function (item) {
      return item.type === 'product' && Number(item.catalog_product_id) === Number(product.id);
    });
    if (existing) {
      existing.quantity = quantity;
    } else {
      local.draft.items.push(productDraftItem(product, quantity));
    }
    renderDraftItems();
    setScanFeedback('Producto agregado: ' + product.title, 'success');
  }

  function addScannedItem(type, item) {
    if (!local.draft || !item) return;
    if (type === 'device') {
      const result = pushDeviceDraft(item);
      if (result === 'added') {
        setScanFeedback('Equipo agregado: ' + item.title, 'success');
      } else if (result === 'duplicate') {
        setScanFeedback('Ese equipo ya está en el préstamo.', 'warning');
      }
      return;
    }
    const stock = Number(item.stock || 0);
    const existing = local.draft.items.find(function (row) {
      return row.type === 'product' && Number(row.catalog_product_id) === Number(item.id);
    });
    const current = existing ? Number(existing.quantity || 0) : 0;
    if (current + 1 > stock) {
      setScanFeedback('Solo hay ' + stock + ' unidades disponibles.', 'warning');
      return;
    }
    if (existing) {
      existing.quantity = current + 1;
    } else {
      local.draft.items.push(productDraftItem(item, 1));
    }
    renderDraftItems();
    setScanFeedback('Producto agregado: ' + item.title, 'success');
  }

  async function scanLoanCode(code) {
    const value = String(code || '').trim();
    if (!value || !local.draft) return;
    try {
      const result = await App.api(
        App.withStoreQuery('/api/loans/scan?code=' + encodeURIComponent(value))
      );
      addScannedItem(result.type, result.item);
    } catch (error) {
      setScanFeedback((error && error.message) || 'No se pudo buscar el código.', 'error');
    }
    App.focusScanner('#loan-scan');
  }

  function loanForm(options) {
    const canCross = !!options.can_cross_store;
    const typeOptions = canCross
      ? '<option value="persona">A persona</option><option value="entre_tiendas">Entre tiendas</option>'
      : '<option value="persona">A persona</option>';
    const deviceOptions = options.devices.map(function (device) {
      const specs = [device.color, device.memory_gb ? device.memory_gb + ' GB' : '', device.battery_percent != null ? device.battery_percent + '%' : '']
        .filter(Boolean).join(' · ');
      return '<option value="' + device.id + '">' +
        App.escapeHtml(device.title + ' · ' + device.imei + (specs ? ' · ' + specs : '')) +
        '</option>';
    }).join('');
    const productOptions = options.products.map(function (product) {
      return '<option value="' + product.id + '">' +
        App.escapeHtml(product.title + ' · SKU ' + product.sku + ' · stock ' + product.stock) +
        '</option>';
    }).join('');
    const storeOptions = options.stores.map(function (store) {
      return '<option value="' + store.id + '">' + App.escapeHtml(store.name + ' · ' + store.code) + '</option>';
    }).join('');

    return [
      '<div class="form-grid">',
      '  <div class="form-group">',
      '    <label for="loan-type-select">Tipo de préstamo</label>',
      '    <select id="loan-type-select"' + (canCross ? '' : ' disabled') + '>' + typeOptions + '</select>',
      canCross ? '' : '    <span class="form-hint">Los vendedores solo registran préstamos a personas.</span>',
      '  </div>',
      '  <div class="form-group" id="loan-destination-wrap" hidden>',
      '    <label for="loan-destination">Tienda destino <span class="required">*</span></label>',
      '    <select id="loan-destination"><option value="">Selecciona una tienda</option>' + storeOptions + '</select>',
      '  </div>',
      '</div>',
      '<div class="form-group" id="loan-term-wrap">',
      '  <label for="loan-term-days">Plazo para pagar (días) <span class="required">*</span></label>',
      '  <input type="number" id="loan-term-days" min="1" max="' + Number(options.max_term_days || 365) + '" step="1" value="3">',
      '  <span class="form-hint">Escribe cualquier cantidad de días: 3 días, 7 días, 30 días…</span>',
      '</div>',
      '<div id="loan-person-wrap">',
      '  <div class="form-section mt-2">',
      '    <h3>Persona que recibe</h3>',
      '    <div class="selected-person" id="loan-selected-person" hidden></div>',
      '    <div id="loan-person-search-wrap">',
      '      <div class="form-group">',
      '        <label for="loan-person-search">Buscar persona</label>',
      '        <input type="search" id="loan-person-search" autocomplete="off" placeholder="Nombre, cédula o teléfono">',
      '      </div>',
      '      <div class="result-list" id="loan-person-results"></div>',
      '    </div>',
      '    <div id="loan-person-fields">',
      '      <p class="form-hint mb-2">Si no seleccionas una persona existente, estos datos crean una nueva.</p>',
      '      <div class="form-grid">',
      '        <div class="form-group">',
      '          <label for="loan-person-doc-type">Tipo de documento</label>',
      '          <select id="loan-person-doc-type">',
      '            <option value="CC">Cédula de ciudadanía</option>',
      '            <option value="CE">Cédula de extranjería</option>',
      '            <option value="NIT">NIT</option>',
      '            <option value="PAS">Pasaporte</option>',
      '          </select>',
      '        </div>',
      '        <div class="form-group">',
      '          <label for="loan-person-document">Número de documento <span class="required">*</span></label>',
      '          <input type="text" id="loan-person-document" inputmode="numeric" maxlength="20">',
      '        </div>',
      '        <div class="form-group">',
      '          <label for="loan-person-first">Nombres <span class="required">*</span></label>',
      '          <input type="text" id="loan-person-first" maxlength="100">',
      '        </div>',
      '        <div class="form-group">',
      '          <label for="loan-person-last">Apellidos <span class="required">*</span></label>',
      '          <input type="text" id="loan-person-last" maxlength="100">',
      '        </div>',
      '        <div class="form-group span-2">',
      '          <label for="loan-person-phone">Teléfono</label>',
      '          <input type="tel" id="loan-person-phone" maxlength="30">',
      '        </div>',
      '      </div>',
      '    </div>',
      '  </div>',
      '</div>',
      '<div class="form-section mt-2">',
      '  <h3>Ítems del préstamo</h3>',
      '  <div class="form-group">',
      '    <label for="loan-scan">Escanear código de barras o IMEI</label>',
      '    <div class="scan-row">',
      '      <div class="input-with-cam flex-1">',
      '        <input type="text" id="loan-scan" autocomplete="off" placeholder="Escanea con lector o cámara...">',
      '        <button class="btn-cam-trigger" id="btn-loan-cam-icon" type="button" aria-label="Escanear con cámara" title="Escanear con cámara del celular">',
      '          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h4l2-3h4l2 3h4a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/><circle cx="12" cy="13" r="4"/></svg>',
      '        </button>',
      '      </div>',
      '      <button class="btn btn-outline scan-cam-btn" id="btn-loan-cam" type="button" title="Escanear con cámara del celular">',
      '        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h4l2-3h4l2 3h4a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/><circle cx="12" cy="13" r="4"/></svg>',
      '        <span>Cámara</span>',
      '      </button>',
      '      <button class="btn btn-ghost" id="btn-loan-scan" type="button">Buscar</button>',
      '    </div>',
      '    <span class="form-hint">El equipo o producto se agrega automáticamente. También puedes usar las listas de abajo.</span>',
      '    <span class="scan-feedback" id="loan-scan-feedback" role="status" aria-live="polite" hidden></span>',
      '  </div>',
      '  <div class="form-grid">',
      '    <div class="form-group span-2">',
      '      <label for="loan-device-select">Equipo en stock</label>',
      '      <div class="scan-row">',
      '        <select id="loan-device-select"><option value="">Selecciona un equipo</option>' + deviceOptions + '</select>',
      '        <button class="btn btn-ghost" id="btn-add-device" type="button">Agregar equipo</button>',
      '      </div>',
      '    </div>',
      '    <div class="form-group span-2">',
      '      <label for="loan-product-select">Producto por cantidad</label>',
      '      <div class="scan-row loan-product-row">',
      '        <select id="loan-product-select"><option value="">Selecciona un producto</option>' + productOptions + '</select>',
      '        <input type="number" id="loan-product-qty" min="1" max="999" step="1" value="1" aria-label="Cantidad">',
      '        <button class="btn btn-ghost" id="btn-add-product" type="button">Agregar producto</button>',
      '      </div>',
      '    </div>',
      '  </div>',
      '  <div class="draft-items" id="loan-draft-items"></div>',
      '  <div class="draft-total" id="loan-total-preview" hidden></div>',
      '</div>',
      '<div class="form-section mt-2">',
      '  <div class="form-group">',
      '    <label for="loan-notes">Notas</label>',
      '    <textarea id="loan-notes" maxlength="2000" placeholder="Motivo del préstamo, condiciones, accesorios…"></textarea>',
      '  </div>',
      '</div>',
    ].join('');
  }

  function bindLoanForm() {
    setScanFeedback('');
    const typeSelect = el('loan-type-select');
    if (typeSelect) typeSelect.addEventListener('change', toggleTypeSections);

    App.attachScanner('#loan-scan', scanLoanCode);

    function openLoanCam() {
      App.openCameraScanner(scanLoanCode, {
        title: 'Préstamos · Escanear código o IMEI',
        targetInput: '#loan-scan'
      }).catch(function (err) {
        console.warn('Camera scanner:', err);
      });
    }

    const loanCamBtn = el('btn-loan-cam');
    if (loanCamBtn) loanCamBtn.addEventListener('click', openLoanCam);
    const loanCamIconBtn = el('btn-loan-cam-icon');
    if (loanCamIconBtn) loanCamIconBtn.addEventListener('click', openLoanCam);

    const scanButton = el('btn-loan-scan');
    if (scanButton) {
      scanButton.addEventListener('click', function () {
        const input = el('loan-scan');
        const value = (input.value || '').trim();
        if (!value) {
          input.focus();
          return;
        }
        input.value = '';
        scanLoanCode(value);
      });
    }

    const search = el('loan-person-search');
    if (search) {
      search.addEventListener('input', App.debounce(function () {
        searchPeople((search.value || '').trim());
      }, 300));
    }
    const results = el('loan-person-results');
    if (results) {
      results.addEventListener('click', function (event) {
        const button = event.target.closest('button[data-person-id]');
        if (!button || !local.draft) return;
        const personId = Number(button.getAttribute('data-person-id'));
        App.api('/api/people/' + personId).then(function (person) {
          if (!local.draft) return;
          local.draft.person = person;
          renderSelectedPerson();
        }).catch(App.showError);
      });
    }
    const selected = el('loan-selected-person');
    if (selected) {
      selected.addEventListener('click', function (event) {
        if (!event.target.closest('button[data-change-person]') || !local.draft) return;
        local.draft.person = null;
        renderSelectedPerson();
        if (el('loan-person-search')) el('loan-person-search').value = '';
      });
    }

    const addDevice = el('btn-add-device');
    if (addDevice) addDevice.addEventListener('click', addDeviceItem);
    const addProduct = el('btn-add-product');
    if (addProduct) addProduct.addEventListener('click', addProductItem);

    const draft = el('loan-draft-items');
    if (draft) {
      draft.addEventListener('click', function (event) {
        const remove = event.target.closest('button[data-remove-item]');
        if (remove && local.draft) {
          const index = Number(remove.getAttribute('data-remove-item'));
          local.draft.items.splice(index, 1);
          renderDraftItems();
          return;
        }
        const marginButton = event.target.closest('button[data-margin]');
        if (marginButton && local.draft) {
          const index = Number(marginButton.getAttribute('data-index'));
          const step = Number(marginButton.getAttribute('data-margin'));
          const item = local.draft.items[index];
          if (!item) return;
          item.unit_price = toPesos(item.cost) + step;
          renderDraftItems();
        }
      });
      draft.addEventListener('input', function (event) {
        if (!local.draft) return;
        const priceInput = event.target.closest('input[data-price-input]');
        if (priceInput) {
          const index = Number(priceInput.getAttribute('data-price-input'));
          const item = local.draft.items[index];
          if (!item) return;
          item.unit_price = Math.max(0, toPesos(priceInput.value));
          syncDraftItem(index);
          return;
        }
        const marginInput = event.target.closest('input[data-margin-input]');
        if (marginInput) {
          const index = Number(marginInput.getAttribute('data-margin-input'));
          const item = local.draft.items[index];
          if (!item) return;
          item.unit_price = toPesos(item.cost) + Math.max(0, toPesos(marginInput.value));
          const priceField = draft.querySelector('input[data-price-input="' + index + '"]');
          if (priceField) priceField.value = String(item.unit_price);
          syncDraftItem(index);
        }
      });
      draft.addEventListener('change', function (event) {
        if (!local.draft) return;
        const priceInput = event.target.closest('input[data-price-input]');
        if (priceInput) {
          const index = Number(priceInput.getAttribute('data-price-input'));
          const item = local.draft.items[index];
          if (!item) return;
          item.unit_price = Math.max(0, toPesos(priceInput.value));
          priceInput.value = String(item.unit_price);
          syncDraftItem(index);
          return;
        }
        const marginInput = event.target.closest('input[data-margin-input]');
        if (marginInput) {
          const index = Number(marginInput.getAttribute('data-margin-input'));
          const item = local.draft.items[index];
          if (!item) return;
          const margin = Math.max(0, toPesos(marginInput.value));
          item.unit_price = toPesos(item.cost) + margin;
          marginInput.value = String(margin);
          const priceField = draft.querySelector('input[data-price-input="' + index + '"]');
          if (priceField) priceField.value = String(item.unit_price);
          syncDraftItem(index);
        }
      });
    }

    toggleTypeSections();
    renderSelectedPerson();
    renderDraftItems();
    searchPeople('');
  }

  async function openNewLoan() {
    if (!storeId()) {
      await App.fire({
        icon: 'warning',
        title: 'Selecciona una tienda',
        text: 'Elige la tienda de origen en el filtro superior antes de registrar un préstamo.',
      });
      return;
    }
    let options;
    try {
      options = await App.api(App.withStoreQuery('/api/loans/options'));
    } catch (error) {
      await App.showError(error);
      return;
    }
    if (!options.devices.length && !options.products.length) {
      await App.fire({
        icon: 'warning',
        title: 'Sin ítems disponibles',
        text: 'No hay equipos en stock ni productos por cantidad para prestar en esta tienda.',
      });
      return;
    }
    local.options = options;
    local.draft = { type: 'persona', destinationId: '', person: null, items: [] };

    const result = await App.formFire({
      title: 'Nuevo préstamo',
      html: loanForm(options),
      width: 760,
      showCancelButton: true,
      confirmButtonText: 'Registrar préstamo',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        bindLoanForm();
        App.focusScanner('#loan-scan');
      },
      preConfirm: function () {
        if (!local.draft) return false;
        const typeSelectEl = el('loan-type-select');
        const type = typeSelectEl ? typeSelectEl.value : 'persona';
        const payload = {
          store_id: storeId(),
          loan_type: type,
          notes: (el('loan-notes').value || '').trim(),
          items: local.draft.items.map(function (item) {
            if (item.type === 'device') {
              return type === 'persona'
                ? { type: 'device', device_id: item.device_id, unit_price: Number(item.unit_price || 0) }
                : { type: 'device', device_id: item.device_id };
            }
            return type === 'persona'
              ? {
                type: 'product',
                catalog_product_id: item.catalog_product_id,
                quantity: item.quantity,
                unit_price: Number(item.unit_price || 0),
              }
              : { type: 'product', catalog_product_id: item.catalog_product_id, quantity: item.quantity };
          }),
        };

        if (type === 'entre_tiendas') {
          const destination = Number(el('loan-destination').value || 0);
          if (!destination) {
            window.Swal.showValidationMessage('Selecciona la tienda destino.');
            return false;
          }
          if (destination === Number(storeId())) {
            window.Swal.showValidationMessage('La tienda destino debe ser distinta a la de origen.');
            return false;
          }
          payload.destination_store_id = destination;
        } else if (local.draft.person) {
          payload.person_id = local.draft.person.id;
        } else {
          const documentNumber = (el('loan-person-document').value || '').trim();
          const firstName = (el('loan-person-first').value || '').trim();
          const lastName = (el('loan-person-last').value || '').trim();
          if (!/^\d{6,12}$/.test(documentNumber)) {
            window.Swal.showValidationMessage('El documento debe tener entre 6 y 12 dígitos.');
            return false;
          }
          if (!firstName || !lastName) {
            window.Swal.showValidationMessage('Escribe nombres y apellidos de la persona.');
            return false;
          }
          payload.person = {
            document_type: el('loan-person-doc-type').value,
            document_number: documentNumber,
            first_name: firstName,
            last_name: lastName,
            phone: (el('loan-person-phone').value || '').trim(),
          };
        }

        if (type === 'persona') {
          const days = Number(el('loan-term-days').value || 0);
          const maxDays = Number(options.max_term_days || 365);
          if (!Number.isInteger(days) || days < 1 || days > maxDays) {
            window.Swal.showValidationMessage('El plazo debe ser un número entero de días entre 1 y ' + maxDays + '.');
            return false;
          }
          payload.days = days;
          const invalid = local.draft.items.some(function (item) {
            const price = Number(item.unit_price || 0);
            return !(price > 0) || (canSeeCosts() && price < Number(item.cost || 0));
          });
          if (invalid) {
            window.Swal.showValidationMessage('Cada ítem necesita un precio mayor que cero y no menor al costo.');
            return false;
          }
          if (!(draftTotal() > 0)) {
            window.Swal.showValidationMessage('El total a cobrar debe ser mayor que cero.');
            return false;
          }
        }

        if (!payload.items.length) {
          window.Swal.showValidationMessage('Agrega al menos un equipo o producto al préstamo.');
          return false;
        }
        return payload;
      },
    }, function (value) {
      return App.api('/api/loans', { method: 'POST', body: value });
    });

    if (!result.isConfirmed || !result.value) return;

    try {
      const loan = result.saved;
      App.toast('Préstamo registrado.', 'success');
      await loadLoans();
      await openDetail(loan.id);
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  // -----------------------------------------------------------------------
  // Eventos y arranque
  // -----------------------------------------------------------------------
  function bindEvents() {
    el('btn-loans-refresh').addEventListener('click', function () { loadLoans(); });
    el('btn-new-loan').addEventListener('click', openNewLoan);
    el('loan-search').addEventListener('input', App.debounce(loadLoans, 350));
    ['loan-status', 'loan-type', 'loan-overdue'].forEach(function (id) {
      el(id).addEventListener('change', loadLoans);
    });
    el('btn-loans-clear').addEventListener('click', function () {
      el('loan-search').value = '';
      el('loan-status').value = '';
      el('loan-type').value = '';
      el('loan-overdue').value = '';
      loadLoans();
    });
    el('loans-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const id = Number(button.getAttribute('data-id'));
      const loan = local.loans.find(function (item) { return item.id === id; });
      if (!loan) return;
      const action = button.getAttribute('data-action');
      if (action === 'view') openDetail(id);
      else runLoanAction(action, loan);
    });
  }

  function openFromQuery() {
    const params = new URLSearchParams(window.location.search);
    const id = Number(params.get('loan'));
    if (id) openDetail(id);
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard(['loans', 'loans_request']))) return;

    try {
      setText('stat-loans-days', 'Plazo de pago cumplido');
      await App.initStorePicker('page-store', function () {
        loadLoans();
      }, { allowAll: true });
      bindEvents();
      await loadLoans();
      openFromQuery();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
