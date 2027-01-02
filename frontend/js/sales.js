/* Punto de venta: carrito, escaneo, cliente, pago y comprobante */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    products: [],
    devices: [],
    categories: [],
    cart: [],
    buyer: null,
    tradeIn: null,
    layaway: null,
    tab: 'device',
    query: '',
    page: 1,
    optionsRequest: 0,
    checkoutBusy: false,
    draftReady: false,
  };

  const DRAFT_KEY = 'monster_sale_draft';
  const DRAFT_HOURS = 12;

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

  /* Lo escrito a mano se lee como se ve en pantalla: "10.000" y "10,000" son
     diez mil. Un valor sin número todavía no aporta nada al carrito. */
  function cents(value) {
    const amount = typeof value === 'string' ? App.parseMoney(value) : Number(value || 0);
    if (!Number.isFinite(amount)) return 0;
    return Math.round(amount * 100);
  }

  function moneyInputText(value) {
    return App.escapeHtml(App.formatMoneyInput(value));
  }

  function fromCents(value) {
    return Math.round(Number(value || 0)) / 100;
  }

  // -----------------------------------------------------------------------
  // Catálogo
  // -----------------------------------------------------------------------
  function itemKey(kind, id) {
    return kind + ':' + id;
  }

  function serialText(value) {
    return (/^(TAB|REL)-/i.test(String(value || '')) ? 'Código ' : 'IMEI ') + value;
  }

  function serialLabel(value) {
    return /^(TAB|REL)-/i.test(String(value || '')) ? 'Código' : 'IMEI';
  }

  function deviceSubtitle(device) {
    const parts = [serialText(device.imei)];
    if (device.color) parts.push(device.color);
    if (device.memory_gb) parts.push(device.memory_gb + ' GB');
    if (device.battery_percent !== null && device.battery_percent !== undefined) {
      parts.push('Batería ' + device.battery_percent + '%');
    }
    parts.push(App.conditionLabel(device.condition));
    return parts.join(' · ');
  }

  function productSubtitle(product) {
    const parts = [];
    if (product.sku) parts.push('SKU ' + product.sku);
    if (product.category_name) parts.push(product.category_name);
    parts.push('Stock ' + product.stock);
    return parts.join(' · ');
  }

  function renderResults() {
    const container = el('pos-results');
    if (!container) return;
    const entries = local.devices.concat(local.products);
    if (!entries.length) {
      container.innerHTML = '<p class="result-empty">Sin ' + (local.tab === 'device' ? 'equipos' : 'productos') +
        ' que coincidan en esta tienda. Revisa el filtro, mira en ' +
        (local.tab === 'device' ? 'Productos' : 'Equipos') + ' o escanea otro código.</p>';
      return;
    }
    container.innerHTML = entries.map(function (item) {
      const kind = item.type;
      const inCart = local.cart.some(function (row) {
        return row.key === itemKey(kind, item.id);
      });
      const badge = kind === 'device'
        ? '<span class="badge badge-en_stock">En stock</span>'
        : '<span class="badge badge-info">' + item.stock + ' disp.</span>';
      return [
        '<button class="pos-item' + (inCart ? ' is-in-cart' : '') + '" type="button"',
        ' data-kind="' + kind + '" data-id="' + item.id + '">',
        '<span class="pos-item-main">',
        '<strong>' + App.escapeHtml(item.title) + '</strong>',
        '<span class="cell-muted">' + App.escapeHtml(
          kind === 'device' ? deviceSubtitle(item) : productSubtitle(item)
        ) + '</span>',
        '</span>',
        '<span class="pos-item-side">',
        '<strong>' + App.formatMoney(item.price) + '</strong>',
        badge,
        '</span>',
        '</button>',
      ].join('');
    }).join('');
  }

  async function loadOptions(page = 1) {
    const store = storeId();
    const query = local.query;
    const request = ++local.optionsRequest;
    const current = () => request === local.optionsRequest && store === storeId() && query === local.query;
    const list = el('pos-results');
    const pagination = el('pos-pagination');
    pagination.hidden = true;
    if (!store) {
      list.innerHTML = '<p class="result-empty">Selecciona una tienda para vender.</p>';
      setText('pos-store-label', '—');
      setText('pos-available', '—');
      list.removeAttribute('aria-busy');
      return;
    }
    const params = new URLSearchParams({ store_id: store, kind: local.tab, page: page, page_size: 30 });
    if (query) params.set('search', query);
    list.setAttribute('aria-busy', 'true');
    try {
      const data = await App.api('/api/sales/options?' + params.toString());
      if (!current()) return;
      local.products = data.products;
      local.devices = data.devices;
      local.page = data.page;
      setText('pos-available', data.product_count + ' productos · ' + data.device_count + ' equipos');
      setText('pos-store-label', data.store_name || '—');
      setText('pos-page', 'Página ' + local.page);
      el('pos-prev').disabled = local.page <= 1;
      el('pos-next').disabled = !data.has_more;
      pagination.hidden = local.page <= 1 && !data.has_more;
      renderResults();
    } catch (error) {
      if (current()) throw error;
    } finally {
      if (current()) list.removeAttribute('aria-busy');
    }
  }

  function addDevice(device) {
    const key = itemKey('device', device.id);
    if (local.cart.some(function (row) { return row.key === key; })) {
      App.toast('Ese equipo ya está en la venta.', 'info');
      return;
    }
    local.cart.push({
      key: key,
      kind: 'device',
      id: device.id,
      imei: device.imei,
      title: device.title,
      subtitle: deviceSubtitle(device),
      price: Number(device.price || 0),
      discount: 0,
      quantity: 1,
      maxStock: 1,
    });
    App.toast('Equipo agregado.', 'success');
  }

  function addProduct(product, quantity) {
    const key = itemKey('product', product.id);
    const existing = local.cart.find(function (row) { return row.key === key; });
    const amount = Math.max(1, Number(quantity || 1));
    if (existing) {
      if (existing.quantity + amount > existing.maxStock) {
        App.toast('Solo hay ' + existing.maxStock + ' unidades disponibles.', 'warning');
        return;
      }
      existing.quantity += amount;
    } else {
      if (amount > Number(product.stock || 0)) {
        App.toast('Solo hay ' + product.stock + ' unidades disponibles.', 'warning');
        return;
      }
      local.cart.push({
        key: key,
        kind: 'product',
        id: product.id,
        title: product.title,
        subtitle: productSubtitle(product),
        price: Number(product.price || 0),
        discount: 0,
        quantity: amount,
        maxStock: Number(product.stock || 0),
      });
    }
  }

  function addEntry(kind, item) {
    if (kind === 'device') addDevice(item);
    else addProduct(item, 1);
    renderResults();
    renderCart();
  }

  // -----------------------------------------------------------------------
  // Escaneo
  // -----------------------------------------------------------------------
  function scanCode(code) {
    const value = String(code || '').trim();
    if (!value) return Promise.resolve();
    const store = storeId();
    if (!store) {
      return App.fire({
        icon: 'info',
        title: 'Selecciona una tienda',
        text: 'El punto de venta trabaja sobre una tienda concreta.',
      });
    }
    return App.api(
      App.withStoreQuery('/api/sales/scan?code=' + encodeURIComponent(value))
    ).then(function (data) {
      if (store !== storeId()) return;
      addEntry(data.type, data.item);
      App.focusScanner('#pos-scan');
    }).catch(function (error) {
      App.showError(error).then(function () {
        App.focusScanner('#pos-scan');
      });
    });
  }

  // -----------------------------------------------------------------------
  // Carrito
  // -----------------------------------------------------------------------
  function lineGrossCents(row) {
    return cents(row.price) * Number(row.quantity || 0);
  }

  function lineDiscountCents(row) {
    const value = Number(row.discount || 0);
    if (!Number.isFinite(value) || value < 0) return 0;
    return cents(value);
  }

  function isGiftRow(row) {
    return row.kind === 'product' && !!row.gift;
  }

  function giftRowValueCents(row) {
    if (!isGiftRow(row)) return 0;
    if (row.giftValue !== undefined && row.giftValue !== null && row.giftValue !== '') {
      return cents(row.giftValue);
    }
    return lineGrossCents(row);
  }

  /* Valor de los obsequios: se descuenta del valor de venta del teléfono */
  function giftCents() {
    return local.cart.reduce(function (sum, row) {
      return sum + giftRowValueCents(row);
    }, 0);
  }

  function deviceLineTotalCents(row) {
    const rawTotal = Math.max(0, lineGrossCents(row) - lineDiscountCents(row));
    const totalGifts = giftCents();
    if (totalGifts <= 0) return rawTotal;
    const allDevicesGross = local.cart.reduce(function (sum, r) {
      return r.kind === 'device' ? sum + Math.max(0, lineGrossCents(r) - lineDiscountCents(r)) : sum;
    }, 0);
    if (allDevicesGross <= 0) return rawTotal;
    const share = Math.round(totalGifts * (rawTotal / allDevicesGross));
    return Math.max(0, rawTotal - share);
  }

  function lineTotalCents(row) {
    if (isGiftRow(row)) return 0;
    if (row.kind === 'device') return deviceLineTotalCents(row);
    return Math.max(0, lineGrossCents(row) - lineDiscountCents(row));
  }

  function cartSubtotalCents() {
    return local.cart.reduce(function (sum, row) {
      if (isGiftRow(row)) return sum;
      return sum + lineGrossCents(row);
    }, 0);
  }

  function cartDiscountCents() {
    return local.cart.reduce(function (sum, row) {
      if (isGiftRow(row)) return sum;
      return sum + lineDiscountCents(row);
    }, 0);
  }

  function tradeInCents() {
    return local.tradeIn ? cents(local.tradeIn.purchase_price) : 0;
  }

  /* Abono de un apartado. Si el apartado se venció o canceló, lo que queda es
     saldo y solo cubre accesorios que no sean obsequio. */
  function depositCents() {
    if (!local.layaway) return 0;
    if (local.layaway.status === 'activo') return cents(local.layaway.deposit_amount);
    const accessories = local.cart.reduce(function (sum, row) {
      return row.kind === 'product' && !isGiftRow(row)
        ? sum + Math.max(0, lineGrossCents(row) - lineDiscountCents(row))
        : sum;
    }, 0);
    const available = cartSubtotalCents() - cartDiscountCents() - tradeInCents();
    return Math.max(0, Math.min(cents(local.layaway.credit_balance), accessories, available));
  }

  function chargeableCents() {
    return Math.max(0, cartSubtotalCents() - cartDiscountCents() - tradeInCents() - depositCents());
  }

  function renderLayaway() {
    const notice = el('layaway-notice');
    const item = local.layaway;
    notice.hidden = !item;
    if (!item) return;
    const active = item.status === 'activo';
    const person = item.person ? item.person.full_name : 'el cliente';
    notice.innerHTML = '<span><strong>' + App.escapeHtml((active ? 'Entrega del apartado ' : 'Saldo del apartado ') + item.number) + '</strong><br>' +
      App.escapeHtml(active
        ? 'Se descuenta el abono de ' + App.formatMoney(item.deposit_amount) + ' de ' + person + '.'
        : person + ' tiene ' + App.formatMoney(item.credit_balance) + ' para accesorios. Agrega los que se lleva.') +
      (active && item.trade_in_value > 0
        ? '<br>' + App.escapeHtml('Entrega ' + item.trade_in_description + ' por ' + App.formatMoney(item.trade_in_value) + ' (estimado). Regístralo como retoma.')
        : '') + '</span>';
  }

  function clearLayaway() {
    if (!local.layaway) return;
    local.layaway = null;
    renderLayaway();
    window.history.replaceState(null, '', '/ventas');
  }

  /* /ventas?apartado=ID deja lista la entrega o el uso del saldo. */
  async function loadLayaway(item) {
    if (item.status !== 'activo' && !(item.credit_balance > 0)) {
      window.history.replaceState(null, '', '/ventas');
      await App.fire({ icon: 'info', title: 'Apartado cerrado', text: 'El apartado ' + item.number + ' no tiene saldo ni equipo por entregar.' });
      return;
    }
    local.layaway = item;
    local.buyer = item.person;
    if (item.status === 'activo') {
      addDevice(Object.assign({}, item.sale_item, { price: item.agreed_price }));
    } else {
      selectTab('product');
    }
    renderSelectedBuyer();
    renderLayaway();
    renderCart();
    renderResults();
  }

  function deviceLinesCents() {
    return local.cart.reduce(function (sum, row) {
      return row.kind === 'device' ? sum + Math.max(0, lineGrossCents(row) - lineDiscountCents(row)) : sum;
    }, 0);
  }

  function cartTotalCents() {
    return chargeableCents();
  }

  function hasDevices() {
    return local.cart.some(function (row) { return row.kind === 'device'; });
  }

  function setRowGift(key, checked) {
    const giftRow = local.cart.find(function (item) { return item.key === key; });
    if (!giftRow) return;
    if (checked && !hasDevices()) {
      giftRow.gift = false;
      App.fire({
        icon: 'warning',
        title: 'Falta el teléfono',
        text: 'Debes tener al menos un teléfono en la venta para regalar un accesorio.',
      });
      renderCart();
      return;
    }
    giftRow.gift = !!checked;
    if (giftRow.gift) {
      if (giftRow.giftValue === undefined || giftRow.giftValue === null || giftRow.giftValue === '') {
        giftRow.giftValue = (giftRow.discount && Number(giftRow.discount) > 0) ? giftRow.discount : (giftRow.price || 10000);
      }
      giftRow.discount = 0;
    }
    renderCart();
  }

  function talonarioValue() {
    const input = el('cart-talonario');
    return input ? input.value.replace(/\s+/g, '').toUpperCase() : '';
  }

  function syncTalonarioField() {
    const input = el('cart-talonario');
    if (!input) return;
    const needed = hasDevices();
    input.required = needed;
    const hint = el('talonario-hint');
    if (hint) {
      hint.textContent = needed
        ? 'Obligatorio: esta venta incluye equipos serializados.'
        : 'Solo aplica a teléfonos, tablets, relojes y portátiles. Puedes dejarlo vacío.';
    }
  }

  function renderCart() {
    const container = el('cart-items');
    if (!container) return;
    if (!local.cart.length) {
      container.innerHTML = '<p class="result-empty">Agrega productos o equipos para comenzar.</p>';
    } else {
      container.innerHTML = local.cart.map(function (row) {
        const controls = row.kind === 'product'
          ? [
            '<div class="qty-control" aria-label="Cantidad">',
            '<button type="button" class="qty-btn" data-cart-action="minus" data-key="' + row.key + '" aria-label="Quitar una unidad">−</button>',
            '<span>' + row.quantity + '</span>',
            '<button type="button" class="qty-btn" data-cart-action="plus" data-key="' + row.key + '" aria-label="Agregar una unidad">+</button>',
            '</div>',
          ].join('')
          : '<span class="badge badge-info">' + serialLabel(row.imei) + '</span>';
        const priceField = row.kind === 'device'
          ? [
            '<label class="cart-field">',
            '<span>Precio · ' + App.escapeHtml(row.title) + '</span>',
            '<input type="text" class="cart-input" data-cart-action="price" data-key="' + row.key + '"',
            ' inputmode="decimal" autocomplete="off" aria-label="Precio de ' + App.escapeHtml(row.title) + '"',
            ' value="' + moneyInputText(row.price) + '">',
            '</label>',
          ].join('')
          : [
            '<div class="cart-field">',
            '<span>Precio</span>',
            '<span class="cart-static">' + App.formatMoney(row.price) + ' c/u</span>',
            '</div>',
          ].join('');
        const giftRow = isGiftRow(row);
        let devGiftDeduction = 0;
        if (row.kind === 'device') {
          const rawTotal = Math.max(0, lineGrossCents(row) - lineDiscountCents(row));
          const totalGifts = giftCents();
          const allDevGross = local.cart.reduce(function (sum, r) {
            return r.kind === 'device' ? sum + Math.max(0, lineGrossCents(r) - lineDiscountCents(r)) : sum;
          }, 0);
          if (totalGifts > 0 && allDevGross > 0) {
            devGiftDeduction = Math.round(totalGifts * (rawTotal / allDevGross));
          }
        }
        const discountField = [
          '<label class="cart-field">',
          '<span>' + (giftRow ? 'Valor del obsequio' : 'Descuento') + ' · ' + App.escapeHtml(row.title) + '</span>',
          '<input type="text" class="cart-input' + (giftRow ? ' is-gift-value' : '') + '" data-cart-action="' + (giftRow ? 'gift-value' : 'discount') + '" data-key="' + row.key + '"',
          ' inputmode="decimal" autocomplete="off" aria-label="' + (giftRow ? 'Valor del obsequio de ' : 'Descuento de ') + App.escapeHtml(row.title) + '"',
          ' value="' + moneyInputText(giftRow ? (row.giftValue !== undefined ? row.giftValue : row.price) : row.discount) + '">',
          giftRow ? '<span class="form-hint" style="font-size:11px;color:var(--text-muted);display:block;margin-top:2px;">Se resta internamente del teléfono y entra al plante de accesorios</span>' : '',
          '</label>',
        ].join('');
        return [
          '<div class="cart-item" data-key="' + row.key + '">',
          '<div class="cart-item-main">',
          '<strong>' + App.escapeHtml(row.title) + '</strong>',
          '<span class="cell-muted">' + App.escapeHtml(row.subtitle) + '</span>',
          '</div>',
          '<div class="cart-item-edit">',
          priceField,
          discountField,
          row.kind === 'product'
            ? [
              '<label class="cart-field cart-gift-field">',
              '<input type="checkbox" class="cart-check" data-cart-action="gift" data-key="' + row.key + '"' + (row.gift ? ' checked' : '') + '>',
              '<span>Obsequio</span>',
              '</label>',
            ].join('')
            : '',
          '</div>',
          '<div class="cart-item-side">',
          controls,
          giftRow
            ? '<span class="badge badge-success">Obsequio ($ 0 al cliente)</span>' +
              '<span class="cart-line-total" data-line-total="' + row.key + '">$ 0</span>' +
              '<span class="cell-muted" style="font-size:11px;display:block;" data-gift-internal="' + row.key + '">Interno: ' + App.formatMoney(fromCents(giftRowValueCents(row))) + '</span>'
            : (row.kind === 'device' && devGiftDeduction > 0
              ? '<span class="badge badge-info" data-device-gift="' + row.key + '" title="Internamente se descuenta del teléfono y entra al plante de accesorios">Interno BD: ' + App.formatMoney(fromCents(deviceLineTotalCents(row))) + ' (−' + App.formatMoney(fromCents(devGiftDeduction)) + ')</span>' +
                '<span class="cart-line-total" data-line-total="' + row.key + '">' + App.formatMoney(fromCents(Math.max(0, lineGrossCents(row) - lineDiscountCents(row)))) + '</span>'
              : '<span class="cart-line-total" data-line-total="' + row.key + '">' + App.formatMoney(fromCents(lineTotalCents(row))) + '</span>'),
          '<button type="button" class="btn btn-ghost btn-sm" data-cart-action="remove" data-key="' + row.key + '">Quitar</button>',
          '</div>',
          '</div>',
        ].join('');
      }).join('');
    }
    const count = local.cart.reduce(function (sum, row) { return sum + Number(row.quantity || 0); }, 0);
    setText('cart-count', count + (count === 1 ? ' ítem' : ' ítems'));
    updateTotals();

    // Sincronizar botón flotante de carrito en vista móvil
    const mobileCartBtn = el('pos-mobile-cart-btn');
    if (mobileCartBtn) {
      if (count > 0) {
        mobileCartBtn.hidden = false;
        setText('pos-mobile-cart-count', count + (count === 1 ? ' artículo' : ' artículos'));
        setText('pos-mobile-cart-total', App.formatMoney(fromCents(cartTotalCents())) + ' →');
      } else {
        mobileCartBtn.hidden = true;
      }
    }
  }

  function updateTotals() {
    const subtotal = fromCents(cartSubtotalCents());
    const discounts = fromCents(cartDiscountCents());
    const total = fromCents(cartTotalCents());
    setText('cart-subtotal', App.formatMoney(subtotal));
    setText('cart-discount-total', App.formatMoney(discounts));
    const gifts = giftCents();
    const giftRow = el('cart-gift-row');
    if (giftRow) giftRow.hidden = gifts <= 0;
    setText('cart-gift-total', App.formatMoney(fromCents(gifts)));
    const tradeIn = fromCents(tradeInCents());
    const tradeInRow = el('cart-trade-in-row');
    if (tradeInRow) tradeInRow.hidden = tradeIn <= 0;
    setText('cart-trade-in-total', '- ' + App.formatMoney(tradeIn));
    const deposit = depositCents();
    el('cart-deposit-row').hidden = deposit <= 0;
    setText('cart-deposit-total', '- ' + App.formatMoney(fromCents(deposit)));
    setText('cart-total', App.formatMoney(total));
    setText('pos-total', App.formatMoney(total));
    setText('pos-mobile-cart-total', App.formatMoney(total) + ' →');
    local.cart.forEach(function (row) {
      const gift = isGiftRow(row);
      const line = document.querySelector('[data-line-total="' + row.key + '"]');
      if (line) {
        if (gift) {
          line.textContent = '$ 0';
        } else if (row.kind === 'device') {
          line.textContent = App.formatMoney(fromCents(Math.max(0, lineGrossCents(row) - lineDiscountCents(row))));
        } else {
          line.textContent = App.formatMoney(fromCents(lineTotalCents(row)));
        }
      }
      const giftInternal = document.querySelector('[data-gift-internal="' + row.key + '"]');
      if (giftInternal) {
        giftInternal.textContent = 'Interno: ' + App.formatMoney(fromCents(giftRowValueCents(row)));
      }
      if (row.kind === 'device') {
        const deviceGift = document.querySelector('[data-device-gift="' + row.key + '"]');
        if (deviceGift) {
          let devGiftDeduction = 0;
          const rawTotal = Math.max(0, lineGrossCents(row) - lineDiscountCents(row));
          const totalGifts = giftCents();
          const allDevGross = local.cart.reduce(function (sum, r) {
            return r.kind === 'device' ? sum + Math.max(0, lineGrossCents(r) - lineDiscountCents(r)) : sum;
          }, 0);
          if (totalGifts > 0 && allDevGross > 0) {
            devGiftDeduction = Math.round(totalGifts * (rawTotal / allDevGross));
          }
          if (devGiftDeduction > 0) {
            deviceGift.style.display = '';
            deviceGift.textContent = 'Interno BD: ' + App.formatMoney(fromCents(deviceLineTotalCents(row))) + ' (−' + App.formatMoney(fromCents(devGiftDeduction)) + ')';
          } else {
            deviceGift.style.display = 'none';
          }
        }
      }
      const input = document.querySelector('[data-cart-action="discount"][data-key="' + row.key + '"]');
      if (input) {
        input.classList.toggle('is-invalid', !gift && lineDiscountCents(row) > lineGrossCents(row));
      }
    });
    updateMixedSummary();
    syncTalonarioField();
  }

  function clampRowDiscount(row) {
    const gross = lineGrossCents(row);
    if (lineDiscountCents(row) <= gross) return false;
    row.discount = fromCents(gross);
    return true;
  }

  function changeQuantity(key, delta) {
    const row = local.cart.find(function (item) { return item.key === key; });
    if (!row) return;
    row.quantity = Number(row.quantity || 0) + delta;
    if (row.quantity <= 0) {
      removeRow(key);
      return;
    }
    if (row.quantity > row.maxStock) {
      row.quantity = row.maxStock;
      App.toast('Solo hay ' + row.maxStock + ' unidades disponibles.', 'warning');
    }
    if (clampRowDiscount(row)) {
      App.toast('El descuento se ajustó al valor del artículo.', 'warning');
    }
    renderCart();
  }

  function removeRow(key) {
    local.cart = local.cart.filter(function (row) { return row.key !== key; });
    renderCart();
    renderResults();
  }

  function clearCart(silent) {
    local.cart = [];
    local.tradeIn = null;
    clearLayaway();
    renderTradeIn();
    const notes = el('cart-notes');
    if (notes) notes.value = '';
    const talonario = el('cart-talonario');
    if (talonario) talonario.value = '';
    const payment = el('cart-payment');
    if (payment) payment.value = 'efectivo';
    resetMixed();
    updatePaymentPanel();
    renderCart();
    renderResults();
    if (!silent) App.toast('Venta limpia.', 'info');
  }

  function downloadInvoice(sale) {
    if (!sale || !sale.invoice_path) return;
    const link = document.createElement('a');
    link.href = sale.invoice_path;
    link.rel = 'noopener';
    document.body.appendChild(link);
    link.click();
    link.remove();
    App.toast('Descargando factura PDF…', 'info');
  }

  // -----------------------------------------------------------------------
  // Pago
  // -----------------------------------------------------------------------
  function transferInputs() {
    const holder = el('transfer-rows');
    if (!holder) return [];
    return Array.prototype.slice.call(holder.querySelectorAll('[data-transfer]'));
  }

  function renumberTransfers() {
    const inputs = transferInputs();
    inputs.forEach(function (input, index) {
      const group = input.closest('.form-group');
      if (!group) return;
      const label = group.querySelector('label');
      if (label) {
        label.textContent = inputs.length > 1 ? 'Transferencia ' + (index + 1) : 'Transferencia';
      }
      const remove = group.querySelector('[data-transfer-remove]');
      if (remove) remove.hidden = inputs.length < 2;
    });
  }

  function addTransferRow(value) {
    const holder = el('transfer-rows');
    if (!holder) return null;
    const row = document.createElement('div');
    row.className = 'form-group transfer-row';
    row.innerHTML =
      '<label>Transferencia</label>' +
      '<input type="text" inputmode="decimal" autocomplete="off" value="' + moneyInputText(value || 0) +
        '" data-mixed data-transfer>' +
      '<button class="btn btn-ghost btn-sm" type="button" data-transfer-remove>Quitar</button>';
    holder.appendChild(row);
    const input = row.querySelector('[data-transfer]');
    input.addEventListener('input', updateMixedSummary);
    renumberTransfers();
    return input;
  }

  function resetMixed() {
    const holder = el('transfer-rows');
    if (holder) holder.innerHTML = '';
    ['mixed-cash', 'mixed-card'].forEach(function (id) {
      const input = el(id);
      if (input) input.value = '0';
    });
    addTransferRow(0);
  }

  function mixedValues() {
    return {
      efectivo: fromCents(cents((el('mixed-cash') || {}).value)),
      tarjeta: fromCents(cents((el('mixed-card') || {}).value)),
      transfers: transferInputs().map(function (input) {
        return fromCents(cents(input.value));
      }),
    };
  }

  /* Devuelve los métodos elegidos con la clave que guarda el desglose:
     una sola transferencia se llama 'transferencia' y varias 'transferencia_N'. */
  function mixedParts() {
    const method = (el('cart-payment') || {}).value || 'efectivo';
    const values = mixedValues();
    const parts = [];
    if (method === 'mixto') {
      if (cents(values.efectivo) > 0) parts.push(['efectivo', values.efectivo]);
      if (cents(values.tarjeta) > 0) parts.push(['tarjeta', values.tarjeta]);
    }
    values.transfers.forEach(function (value, index) {
      if (cents(value) <= 0) return;
      const key = values.transfers.length === 1 ? 'transferencia' : 'transferencia_' + (index + 1);
      parts.push([key, value]);
    });
    return { method: method, parts: parts };
  }

  function updatePaymentPanel() {
    const method = (el('cart-payment') || {}).value || 'efectivo';
    const show = method === 'mixto' || method === 'transferencia';
    const panel = el('mixed-panel');
    if (panel) panel.hidden = !show;
    if (!show) return;
    const onlyTransfers = method === 'transferencia';
    ['mixed-cash-group', 'mixed-card-group'].forEach(function (id) {
      const node = el(id);
      if (node) node.hidden = onlyTransfers;
    });
    const help = el('mixed-help');
    if (help) {
      help.textContent = onlyTransfers
        ? 'Registra una o varias transferencias. La suma debe coincidir con el total.'
        : 'Reparte el total entre dos o más métodos. La suma debe coincidir exactamente.';
    }
    if (!transferInputs().length) addTransferRow(0);

    const anything = cents((el('mixed-cash') || {}).value) > 0 ||
      cents((el('mixed-card') || {}).value) > 0 ||
      transferInputs().some(function (input) {
        return cents(input.value) > 0;
      });
    if (anything) return;
    const total = fromCents(cartTotalCents());
    if (!total) return;
    if (onlyTransfers) {
      transferInputs()[0].value = App.formatMoneyInput(total);
    } else {
      el('mixed-cash').value = App.formatMoneyInput(total);
    }
    updateMixedSummary();
  }

  function updateMixedSummary() {
    const method = (el('cart-payment') || {}).value || 'efectivo';
    if (method !== 'mixto' && method !== 'transferencia') return;
    const info = mixedParts();
    const sumCents = info.parts.reduce(function (acc, part) {
      return acc + cents(part[1]);
    }, 0);
    const totalCents = cartTotalCents();
    const minimum = method === 'mixto' ? 2 : 1;
    setText('mixed-sum', App.formatMoney(fromCents(sumCents)));
    const hint = el('mixed-hint');
    if (!hint) return;
    if (info.parts.length < minimum) {
      hint.textContent = method === 'mixto'
        ? 'Usa al menos dos métodos.'
        : 'Indica el valor de la transferencia.';
      hint.className = 'stat-hint text-danger';
    } else if (sumCents !== totalCents) {
      hint.textContent = 'Debe sumar exactamente ' + App.formatMoney(fromCents(totalCents)) + '.';
      hint.className = 'stat-hint text-danger';
    } else {
      hint.textContent = 'Coincide con el total.';
      hint.className = 'stat-hint text-success';
    }
  }

  // -----------------------------------------------------------------------
  // Cliente
  // -----------------------------------------------------------------------
  function renderSelectedBuyer() {
    const container = el('buyer-selected');
    if (!container) return;
    if (!local.buyer) {
      container.innerHTML = '<span class="muted small">Sin cliente seleccionado. Los productos por cantidad no lo exigen.</span>';
      return;
    }
    const buyer = local.buyer;
    container.innerHTML = [
      '<div>',
      '  <strong>' + App.escapeHtml(buyer.full_name) + '</strong>',
      '  <p class="small muted">' + App.escapeHtml(buyer.document_type + ' ' + buyer.document_number) +
        (buyer.phone ? ' · ' + App.escapeHtml(buyer.phone) : '') + '</p>',
      '</div>',
      local.layaway ? '' : '<button class="btn btn-ghost btn-sm" type="button" id="btn-change-buyer">Cambiar</button>',
    ].join('');
    if (local.layaway) return;
    el('btn-change-buyer').addEventListener('click', function () {
      local.buyer = null;
      renderSelectedBuyer();
      el('buyer-search').value = '';
      el('buyer-search').focus();
    });
  }

  function renderBuyerResults(people) {
    const container = el('buyer-results');
    if (!container) return;
    if (!people.length) {
      container.innerHTML = '<p class="result-empty">Sin coincidencias. Puedes registrar un cliente nuevo.</p>';
      return;
    }
    container.innerHTML = people.map(function (person) {
      return '<button type="button" class="result-item" data-buyer-id="' + person.id + '">' +
        '<strong>' + App.escapeHtml(person.full_name) + '</strong>' +
        '<span class="cell-muted">' + App.escapeHtml(person.document_type + ' ' + person.document_number) +
        (person.phone ? ' · ' + App.escapeHtml(person.phone) : '') + '</span>' +
        '</button>';
    }).join('');
  }

  async function searchBuyers() {
    const term = (el('buyer-search').value || '').trim();
    try {
      const people = await App.api(
        '/api/people?limit=20&store_id=' + (storeId() || '') + (term ? '&search=' + encodeURIComponent(term) : '')
      );
      renderBuyerResults(people);
    } catch (error) {
      if (error.status !== 401) renderBuyerResults([]);
    }
  }

  function newBuyerForm() {
    App.formFire({
      title: 'Registrar cliente',
      width: 640,
      html: [
        '<div class="form-grid">',
        '  <div class="form-group">',
        '    <label for="buyer-doc-type">Tipo de documento</label>',
        '    <select id="buyer-doc-type">',
        '      <option value="CC">Cédula de ciudadanía</option>',
        '      <option value="CE">Cédula de extranjería</option>',
        '      <option value="NIT">NIT</option>',
        '      <option value="PAS">Pasaporte</option>',
        '    </select>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="buyer-document">Número de documento <span class="required">*</span></label>',
        '    <input type="text" id="buyer-document" inputmode="numeric" maxlength="20">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="buyer-first-name">Nombres <span class="required">*</span></label>',
        '    <input type="text" id="buyer-first-name" maxlength="100">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="buyer-last-name">Apellidos <span class="required">*</span></label>',
        '    <input type="text" id="buyer-last-name" maxlength="100">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="buyer-phone">Teléfono</label>',
        '    <input type="tel" id="buyer-phone" maxlength="30">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="buyer-email">Correo</label>',
        '    <input type="email" id="buyer-email" maxlength="150">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="buyer-address">Dirección</label>',
        '    <input type="text" id="buyer-address" maxlength="200">',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Registrar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      preConfirm: function () {
        const documentNumber = (el('buyer-document').value || '').trim();
        const firstName = (el('buyer-first-name').value || '').trim();
        const lastName = (el('buyer-last-name').value || '').trim();
        if (!/^\d{6,12}$/.test(documentNumber)) {
          window.Swal.showValidationMessage('El número de documento debe tener entre 6 y 12 dígitos.');
          return false;
        }
        if (!firstName || !lastName) {
          window.Swal.showValidationMessage('Escribe nombres y apellidos.');
          return false;
        }
        return {
          document_type: el('buyer-doc-type').value,
          document_number: documentNumber,
          first_name: firstName,
          last_name: lastName,
          phone: (el('buyer-phone').value || '').trim(),
          email: (el('buyer-email').value || '').trim(),
          address: (el('buyer-address').value || '').trim(),
        };
      },
    }, function (value) {
      return App.api('/api/people', { method: 'POST', body: Object.assign({ store_id: storeId() }, value) });
    }).then(async function (result) {
      if (!result.isConfirmed) return;
      try {
        const person = result.saved;
        local.buyer = person;
        renderSelectedBuyer();
        el('buyer-results').innerHTML = '';
        el('buyer-search').value = '';
        App.toast('Cliente registrado.');
      } catch (error) {
        App.closeLoading();
        await App.showError(error);
      }
    });
  }

  // -----------------------------------------------------------------------
  // Retoma / Equipos en parte de pago
  // -----------------------------------------------------------------------
  async function loadCategories() {
    try {
      local.categories = await App.api('/api/catalog/categories?include_inactive=1');
    } catch (e) {
      local.categories = [];
    }
  }

  // Teléfonos primero: es la categoría con la que abre el formulario.
  function serializedCategories() {
    const isPhone = function (category) {
      return window.DeviceCatalog.kindOfCategory(category.name) === 'phone';
    };
    return (local.categories || []).filter(function (category) {
      return category.is_active && category.control_type === 'serializado' && category.allows_used;
    }).sort(function (a, b) {
      return isPhone(b) - isPhone(a);
    });
  }

  function renderTradeIn() {
    const empty = el('trade-in-empty');
    const card = el('trade-in-card');
    const row = el('cart-trade-in-row');
    if (!local.tradeIn) {
      if (empty) empty.hidden = false;
      if (card) card.hidden = true;
      if (row) row.hidden = true;
      return;
    }
    if (empty) empty.hidden = true;
    if (card) card.hidden = false;
    if (row) row.hidden = false;

    const t = local.tradeIn;
    const specs = [];
    if (t.memory_gb) specs.push(t.memory_gb + 'GB');
    if (t.color) specs.push(t.color);
    const specsStr = specs.length ? ' (' + specs.join(' / ') + ')' : '';
    setText('trade-in-title', t.brand + ' ' + t.model + specsStr);

    const sub = [];
    sub.push(t.imei ? 'IMEI: ' + t.imei : 'Código interno auto');
    if (t.condition) sub.push('Condición: ' + t.condition);
    if (t.battery_percent !== null && t.battery_percent !== undefined && t.battery_percent !== '') {
      sub.push('Batería: ' + t.battery_percent + '%');
    }
    if (t.repair_pending) sub.push('Reparación pendiente');
    setText('trade-in-subtitle', sub.join(' · '));

    setText('trade-in-amount', '- ' + App.formatMoney(t.purchase_price));
    setText('cart-trade-in-total', '- ' + App.formatMoney(t.purchase_price));
  }

  function tradeInCatalogFields(node) {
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

  function tradeInCategory(node) {
    const select = node.querySelector('[data-field="category_id"]');
    return (local.categories || []).find(function (c) {
      return c.id === Number(select && select.value);
    }) || null;
  }

  function setTradeInField(node, field, value) {
    const input = node.querySelector('[data-field="' + field + '"]');
    if (!input) return;
    input.value = value === null || value === undefined ? '' : value;
  }

  function syncTradeInImeiMode(node) {
    const category = tradeInCategory(node);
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

  function syncTradeInSimMode(node) {
    const group = node.querySelector('[data-sim-group]');
    if (!group) return;
    const category = tradeInCategory(node);
    const isPhone = window.DeviceCatalog.kindOfCategory(category ? category.name : '') === 'phone';
    group.hidden = !isPhone;
    if (!isPhone) setTradeInField(node, 'sim_type', '');
  }

  const tradeInLaptopCatalog = { tried: false };
  async function ensureTradeInLaptopCatalog() {
    if (tradeInLaptopCatalog.tried) return;
    tradeInLaptopCatalog.tried = true;
    try {
      const payload = await App.api('/api/device-catalog/options?kind=laptop');
      window.DeviceCatalog.setDynamicCatalog('laptop', payload);
    } catch (e) {}
  }

  function syncTradeInSpecsMode(node) {
    const group = node.querySelector('[data-specs-group]');
    if (!group) return;
    const category = tradeInCategory(node);
    const isLaptop = window.DeviceCatalog.kindOfCategory(category ? category.name : '') === 'laptop';
    group.hidden = !isLaptop;
    if (!isLaptop) {
      ['serial_number', 'processor', 'ram_gb', 'storage_gb', 'screen_inches'].forEach(function (field) {
        setTradeInField(node, field, '');
      });
      return;
    }
    ensureTradeInLaptopCatalog();
  }

  async function lookupTradeInImei(node) {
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
      window.DeviceCatalog.apply(tradeInCatalogFields(node), device);
      setTradeInField(node, 'battery_percent', device.battery_percent);
      setTradeInField(node, 'sale_price', device.sale_price);
      setTradeInField(node, 'sim_type', device.sim_type);
      if (device.condition) setTradeInField(node, 'condition', device.condition);
      setTradeInField(node, 'serial_number', device.serial_number);
      setTradeInField(node, 'processor', device.processor);
      setTradeInField(node, 'ram_gb', device.ram_gb);
      setTradeInField(node, 'storage_gb', device.storage_gb);
      setTradeInField(node, 'screen_inches', device.screen_inches);
      syncTradeInImeiMode(node);
      syncTradeInSimMode(node);
      syncTradeInSpecsMode(node);
    } catch (error) {
      if (error.status !== 401 && error.status !== 403) {
        note.hidden = false;
        note.textContent = 'No se pudo consultar el equipo. Puedes continuar manualmente.';
      }
    }
  }

  function bindTradeInModal(modal, existing) {
    if (!modal) return;
    window.DeviceCatalog.bindForm(tradeInCatalogFields(modal));
    syncTradeInImeiMode(modal);
    syncTradeInSimMode(modal);
    syncTradeInSpecsMode(modal);

    const category = modal.querySelector('[data-field="category_id"]');
    if (category) {
      category.addEventListener('change', function () {
        syncTradeInImeiMode(modal);
        syncTradeInSimMode(modal);
        syncTradeInSpecsMode(modal);
        lookupTradeInImei(modal);
      });
    }

    const imei = modal.querySelector('[data-field="imei"]');
    if (imei) {
      imei.addEventListener('input', App.debounce(function () {
        lookupTradeInImei(modal);
      }, 450));
    }

    const camBtn = modal.querySelector('[data-action="scan-imei-cam"]');
    if (camBtn) {
      camBtn.addEventListener('click', function () {
        App.openCameraScanner(function (code) {
          if (!imei) return;
          imei.value = code;
          imei.dispatchEvent(new window.Event('input', { bubbles: true }));
        });
      });
    }

    if (existing) {
      window.DeviceCatalog.apply(tradeInCatalogFields(modal), existing);
      setTradeInField(modal, 'imei', existing.imei);
      setTradeInField(modal, 'battery_percent', existing.battery_percent);
      setTradeInField(modal, 'condition', existing.condition);
      setTradeInField(modal, 'sim_type', existing.sim_type);
      setTradeInField(modal, 'purchase_price', existing.purchase_price);
      setTradeInField(modal, 'sale_price', existing.sale_price);
      setTradeInField(modal, 'observations', existing.observations);
      setTradeInField(modal, 'serial_number', existing.serial_number);
      setTradeInField(modal, 'processor', existing.processor);
      setTradeInField(modal, 'ram_gb', existing.ram_gb);
      setTradeInField(modal, 'storage_gb', existing.storage_gb);
      setTradeInField(modal, 'screen_inches', existing.screen_inches);
      const rep = modal.querySelector('[data-field="repair_pending"]');
      if (rep) rep.checked = !!existing.repair_pending;
      syncTradeInImeiMode(modal);
      syncTradeInSimMode(modal);
      syncTradeInSpecsMode(modal);
    }
  }

  function validateAndCollectTradeIn(modal) {
    if (!modal) return false;
    const value = function (field) {
      const input = modal.querySelector('[data-field="' + field + '"]');
      return input ? String(input.value || '').trim() : '';
    };

    const categoryId = Number(value('category_id'));
    const category = (local.categories || []).find(function (c) { return c.id === categoryId; });
    if (!category) {
      window.Swal.showValidationMessage('Selecciona la categoría del equipo.');
      return false;
    }

    const allowsGen = window.DeviceCatalog.allowsGeneratedSerial(category.name);
    const imei = value('imei');
    if (!allowsGen) {
      if (!imei) {
        window.Swal.showValidationMessage('El IMEI es obligatorio para esta categoría.');
        return false;
      }
      if (!/^\d{15}$/.test(imei)) {
        window.Swal.showValidationMessage('El IMEI debe tener exactamente 15 dígitos numéricos.');
        return false;
      }
      if (!window.DeviceCatalog.luhnCheck(imei)) {
        window.Swal.showValidationMessage('El IMEI no es válido (falla validación Luhn).');
        return false;
      }
    }

    const brand = window.DeviceCatalog.read(
      modal.querySelector('[data-field="brand"]'),
      modal.querySelector('[data-field="brand_other"]')
    );
    const model = window.DeviceCatalog.read(
      modal.querySelector('[data-field="model"]'),
      modal.querySelector('[data-field="model_other"]')
    );
    const color = window.DeviceCatalog.read(
      modal.querySelector('[data-field="color"]'),
      modal.querySelector('[data-field="color_other"]')
    );

    if (!brand) {
      window.Swal.showValidationMessage('Indica la marca del equipo.');
      return false;
    }
    if (!model) {
      window.Swal.showValidationMessage('Indica el modelo del equipo.');
      return false;
    }

    const purchasePrice = Number(value('purchase_price') || 0);
    if (!Number.isFinite(purchasePrice) || purchasePrice <= 0) {
      window.Swal.showValidationMessage('Indica el valor de retoma acordado (debe ser mayor a 0).');
      return false;
    }

    const cartGross = fromCents(cartSubtotalCents() - cartDiscountCents());
    if (cartGross > 0 && purchasePrice > cartGross) {
      window.Swal.showValidationMessage(
        'El valor de retoma (' + App.formatMoney(purchasePrice) +
        ') no puede superar el total de la compra (' + App.formatMoney(cartGross) + ').'
      );
      return false;
    }

    const repInput = modal.querySelector('[data-field="repair_pending"]');
    const repairPending = repInput ? !!repInput.checked : false;

    return {
      category_id: categoryId,
      category_name: category.name,
      imei: imei,
      brand: brand,
      model: model,
      color: color,
      memory_gb: value('memory_gb') ? Number(value('memory_gb')) : null,
      battery_percent: value('battery_percent') !== '' ? Number(value('battery_percent')) : null,
      condition: value('condition') || 'recibido',
      sim_type: value('sim_type') || null,
      purchase_price: purchasePrice,
      sale_price: Number(value('sale_price') || 0),
      repair_pending: repairPending,
      observations: value('observations'),
      serial_number: value('serial_number') || null,
      processor: value('processor') || null,
      ram_gb: value('ram_gb') ? Number(value('ram_gb')) : null,
      storage_gb: value('storage_gb') ? Number(value('storage_gb')) : null,
      screen_inches: value('screen_inches') ? Number(value('screen_inches')) : null,
    };
  }

  function openTradeInModal(existingItem) {
    const estimate = !existingItem && local.layaway && local.layaway.status === 'activo'
      ? local.layaway.trade_in_value : 0;
    const cats = serializedCategories();
    if (!cats.length) {
      App.fire({
        icon: 'warning',
        title: 'Sin categorías para usados',
        text: 'No hay categorías serializadas activas que permitan registrar equipos usados.',
      });
      return;
    }

    const options = cats.map(function (cat) {
      const selected = (existingItem && existingItem.category_id === cat.id) ? ' selected' : '';
      return '<option value="' + cat.id + '"' + selected + '>' + App.escapeHtml(cat.name) + '</option>';
    }).join('');

    const html = [
      '<div class="trade-in-modal-form" style="text-align:left;">',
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
      '          <svg viewBox="0 0 24 24" aria-hidden="true" style="width:18px;height:18px;fill:currentColor;"><path d="M4 7h4l2-3h4l2 3h4a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/><circle cx="12" cy="13" r="4"/></svg>',
      '        </button>',
      '      </div>',
      '      <span class="form-hint" data-imei-hint>Obligatorio: 15 dígitos y validación Luhn.</span>',
      '      <span class="form-hint" data-imei-note hidden></span>',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Marca <span class="required">*</span></label>',
      '      <select data-field="brand"></select>',
      '      <input type="text" data-field="brand_other" maxlength="80" placeholder="Escribe la marca" hidden class="mt-1">',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Modelo <span class="required">*</span></label>',
      '      <select data-field="model"></select>',
      '      <input type="text" data-field="model_other" maxlength="120" placeholder="Escribe el modelo" hidden class="mt-1">',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Color</label>',
      '      <select data-field="color"></select>',
      '      <input type="text" data-field="color_other" maxlength="60" placeholder="Escribe el color" hidden class="mt-1">',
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
      '      <label>Valor de retoma (se descuenta) <span class="required">*</span></label>',
      '      <input type="number" data-field="purchase_price" min="0" step="0.01" value="0">',
      '    </div>',
      '    <div class="form-group">',
      '      <label>Precio estimado de venta</label>',
      '      <input type="number" data-field="sale_price" min="0" step="0.01" value="0">',
      '    </div>',
      '    <div class="form-group span-2">',
      '      <label class="checkbox-row"><input type="checkbox" data-field="repair_pending"><span>Reparación pendiente</span></label>',
      '      <span class="form-hint">El equipo aparecerá en Mantenimientos para enviarlo a servicio.</span>',
      '    </div>',
      '    <div class="form-group span-2">',
      '      <label>Observaciones</label>',
      '      <input type="text" data-field="observations" maxlength="2000" placeholder="Detalles estéticos, rayones, accesorios...">',
      '    </div>',
      '  </div>',
      '</div>',
    ].join('');

    App.fire({
      title: existingItem ? 'Editar equipo de retoma' : 'Recibir equipo en parte de pago (Retoma)',
      width: 760,
      html: html,
      showCancelButton: true,
      confirmButtonText: existingItem ? 'Actualizar retoma' : 'Aplicar retoma',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function (modal) {
        bindTradeInModal(modal, existingItem);
        if (estimate) setTradeInField(modal, 'purchase_price', estimate);
      },
      preConfirm: function () {
        return validateAndCollectTradeIn(window.Swal.getHtmlContainer());
      },
    }).then(function (result) {
      if (result.isConfirmed && result.value) {
        local.tradeIn = result.value;
        renderTradeIn();
        updateTotals();
        App.toast('Retoma de ' + App.formatMoney(local.tradeIn.purchase_price) + ' aplicada.', 'success');
      }
    });
  }

  // -----------------------------------------------------------------------
  // Cobro
  // -----------------------------------------------------------------------
  function buildItems() {
    return local.cart.map(function (row) {
      const discount = fromCents(lineDiscountCents(row));
      if (row.kind === 'device') {
        return {
          type: 'device',
          device_id: row.id,
          unit_price: Number(row.price || 0),
          discount: discount,
        };
      }
      const isGift = !!row.gift;
      const giftVal = isGift ? (row.giftValue !== undefined && row.giftValue !== null ? App.parseMoney(row.giftValue) : Number(row.price || 0)) : 0;
      return {
        type: 'product',
        catalog_product_id: row.id,
        quantity: row.quantity,
        discount: isGift ? 0 : discount,
        is_gift: isGift,
        gift_value: giftVal,
      };
    });
  }

  function buildPayment(totalCents) {
    const method = el('cart-payment').value;
    if (method !== 'mixto' && method !== 'transferencia') {
      return { method: method, breakdown: null };
    }
    const info = mixedParts();
    if (info.parts.length < (method === 'mixto' ? 2 : 1)) {
      return {
        error: method === 'mixto'
          ? 'El pago mixto debe combinar al menos dos métodos.'
          : 'Indica el valor de la transferencia.',
      };
    }
    const sum = info.parts.reduce(function (acc, part) {
      return acc + cents(part[1]);
    }, 0);
    if (sum !== totalCents) {
      return {
        error: 'El desglose suma ' + App.formatMoney(fromCents(sum)) +
          ' y debe sumar ' + App.formatMoney(fromCents(totalCents)) + '.',
      };
    }
    const breakdown = {};
    info.parts.forEach(function (part) {
      breakdown[part[0]] = fromCents(cents(part[1]));
    });
    return { method: method, breakdown: breakdown };
  }

  /* Punto 10: con la caja del día cerrada no se puede cobrar. */
  async function loadCashStatus() {
    const banner = el('cash-warning');
    const button = el('btn-checkout');
    if (!banner) return;
    const store = storeId();
    if (!store) {
      banner.hidden = true;
      if (button) button.disabled = false;
      return;
    }
    try {
      if (button) button.disabled = true;
      const status = await App.api('/api/cash/status?store_id=' + store);
      if (store !== storeId()) return;
      const blocked = !status.is_open;
      banner.textContent = blocked
        ? 'La caja de ' + (status.store_name || 'esta tienda') +
          ' está cerrada. Abre la caja del día antes de cobrar.'
        : '';
      banner.hidden = !blocked;
      if (button) button.disabled = blocked;
    } catch (error) {
      if (store !== storeId()) return;
      banner.hidden = true;
      if (button) button.disabled = false;
    }
  }

  async function checkout() {
    if (local.checkoutBusy) return;
    if (!storeId()) {
      await App.fire({
        icon: 'info',
        title: 'Selecciona una tienda',
        text: 'La venta debe registrarse en una tienda concreta.',
      });
      return;
    }
    if (!local.cart.length) {
      await App.fire({
        icon: 'warning',
        title: 'Carrito vacío',
        text: 'Agrega al menos un producto o equipo para cobrar.',
      });
      return;
    }
    const subtotalCents = cartSubtotalCents();
    const discountCents = cartDiscountCents();
    const invalidRow = local.cart.find(function (row) {
      return lineDiscountCents(row) > lineGrossCents(row);
    });
    if (invalidRow) {
      await App.fire({
        icon: 'warning',
        title: 'Descuento inválido',
        text: 'El descuento de "' + invalidRow.title + '" supera el valor del artículo.',
      });
      return;
    }
    if (discountCents > subtotalCents) {
      await App.fire({
        icon: 'warning',
        title: 'Descuento inválido',
        text: 'El descuento no puede superar el subtotal de la venta.',
      });
      return;
    }
    if ((hasDevices() || local.tradeIn) && !local.buyer) {
      await App.fire({
        icon: 'warning',
        title: 'Falta el cliente',
        text: local.tradeIn
          ? 'Para recibir un equipo en parte de pago (retoma) debes seleccionar o registrar al comprador.'
          : 'Para vender equipos serializados debes seleccionar o registrar al comprador.',
      });
      return;
    }
    const tradeCents = tradeInCents();
    if (tradeCents > (subtotalCents - discountCents)) {
      await App.fire({
        icon: 'warning',
        title: 'Retoma supera la compra',
        text: 'El valor de la retoma no puede superar el valor total de los artículos comprados.',
      });
      return;
    }
    const talonario = talonarioValue();
    if (hasDevices() && !talonario) {
      await App.fire({
        icon: 'warning',
        title: 'Falta el número de talonario',
        text: 'Las ventas con teléfonos, tablets, relojes o portátiles deben indicar la libreta de comprobantes usada.',
      });
      const field = el('cart-talonario');
      if (field) field.focus();
      return;
    }
    const giftsCents = giftCents();
    if (giftsCents > 0 && !hasDevices()) {
      await App.fire({
        icon: 'warning',
        title: 'Falta el equipo',
        text: 'El valor de un obsequio se descuenta de la venta de un equipo: agrega el equipo que lo acompaña.',
      });
      return;
    }
    if (giftsCents > deviceLinesCents()) {
      await App.fire({
        icon: 'warning',
        title: 'Obsequio muy costoso',
        text: 'El valor del obsequio supera el valor de venta de los equipos de la venta.',
      });
      return;
    }
    if (local.layaway && local.layaway.status === 'activo') {
      const inCart = local.cart.some(function (row) {
        return row.key === itemKey('device', local.layaway.device_id);
      });
      const due = subtotalCents - discountCents - tradeCents;
      if (!inCart || depositCents() > due) {
        await App.fire({
          icon: 'warning',
          title: 'Revisa el apartado',
          text: inCart
            ? 'El abono de ' + App.formatMoney(local.layaway.deposit_amount) + ' supera lo que falta por pagar (' + App.formatMoney(fromCents(due)) + ').'
            : 'La venta debe incluir el equipo apartado.',
        });
        return;
      }
    } else if (local.layaway && !depositCents()) {
      await App.fire({ icon: 'warning', title: 'Agrega un accesorio', text: 'El saldo del apartado solo se puede usar en accesorios.' });
      return;
    }
    const totalCents = cartTotalCents();
    const payment = buildPayment(totalCents);
    if (payment.error) {
      await App.fire({ icon: 'warning', title: 'Revisa el pago', text: payment.error });
      return;
    }

    const body = {
      store_id: storeId(),
      person_id: local.buyer ? local.buyer.id : null,
      payment_method: payment.method,
      talonario_number: talonario || null,
      notes: (el('cart-notes').value || '').trim(),
      items: buildItems(),
    };
    if (payment.breakdown) body.payment_breakdown = payment.breakdown;
    if (local.tradeIn) body.trade_in = local.tradeIn;
    if (local.layaway) body.layaway_id = local.layaway.id;

    local.checkoutBusy = true;
    App.loading('Registrando venta…');
    try {
      const sale = await App.api('/api/sales', { method: 'POST', body: body });
      App.closeLoading();
      local.checkoutBusy = false;
      local.buyer = null;
      local.tradeIn = null;
      local.layaway = null;
      renderLayaway();
      window.history.replaceState(null, '', '/ventas');
      renderSelectedBuyer();
      renderTradeIn();
      clearCart(true);
      loadOptions().catch(function (error) {
        console.warn('No se pudo actualizar el catálogo después de la venta.', error);
      });
      App.focusScanner('#pos-scan');

      const result = await App.fire({
        icon: 'success',
        title: 'Venta registrada',
        html: [
          '<p><strong>' + App.escapeHtml(sale.receipt_number) + '</strong></p>',
          '<p class="small muted">Total: <strong>' + App.formatMoney(sale.total) + '</strong> · ' +
            App.escapeHtml(App.paymentLabel(sale.payment_method)) + '</p>',
          '<p class="small muted">Imprime el ticket térmico o descarga la factura en PDF.</p>',
        ].join(''),
        showCancelButton: true,
        showDenyButton: true,
        width: 560,
        confirmButtonText: 'Imprimir térmica',
        denyButtonText: 'Descargar factura PDF',
        cancelButtonText: 'Cerrar',
        reverseButtons: true,
      });
      if (result.isConfirmed) {
        window.open(sale.receipt_path + '?auto=1', '_blank', 'noopener');
      } else if (result.isDenied) {
        downloadInvoice(sale);
      }
    } catch (error) {
      local.checkoutBusy = false;
      if (error.status !== 401) error.message = App.saveErrorMessage(error);
      await App.showError(error);
    } finally {
      if (local.checkoutBusy) local.checkoutBusy = false;
    }
  }

  // -----------------------------------------------------------------------
  // Venta sin terminar: se guarda en esta pestaña al salir de la página y se
  // recupera al volver (recarga, actualización de la app o sesión vencida).
  // -----------------------------------------------------------------------
  function saveDraft() {
    if (!local.draftReady) return;
    try {
      const empty = !local.cart.length && !local.tradeIn && !local.buyer;
      if (empty || App.state.loggedOut) {
        window.sessionStorage.removeItem(DRAFT_KEY);
        return;
      }
      window.sessionStorage.setItem(DRAFT_KEY, JSON.stringify({
        userId: local.userId,
        storeId: storeId(),
        layawayId: local.layaway ? local.layaway.id : null,
        savedAt: Date.now(),
        checkoutBusy: local.checkoutBusy,
        cart: local.cart,
        buyer: local.buyer,
        tradeIn: local.tradeIn,
        talonario: el('cart-talonario').value,
        notes: el('cart-notes').value,
        payment: el('cart-payment').value,
        cash: el('mixed-cash').value,
        card: el('mixed-card').value,
        transfers: transferInputs().map(function (input) { return input.value; }),
      }));
    } catch (error) {
      /* Sin sessionStorage la venta vive solo en la página. */
    }
  }

  function restoreDraft() {
    let draft = null;
    try {
      draft = JSON.parse(window.sessionStorage.getItem(DRAFT_KEY) || 'null');
      window.sessionStorage.removeItem(DRAFT_KEY);
    } catch (error) {
      draft = null;
    }
    local.draftReady = true;
    if (!draft || draft.userId !== local.userId || draft.storeId !== storeId() ||
        draft.layawayId !== (local.layaway ? local.layaway.id : null) ||
        Date.now() - draft.savedAt > DRAFT_HOURS * 3600000) return;

    local.cart = draft.cart;
    local.tradeIn = draft.tradeIn;
    if (!local.layaway) local.buyer = draft.buyer;
    el('cart-talonario').value = draft.talonario;
    el('cart-notes').value = draft.notes;
    el('cart-payment').value = draft.payment;
    resetMixed();
    el('mixed-cash').value = draft.cash;
    el('mixed-card').value = draft.card;
    draft.transfers.forEach(function (value, index) {
      const input = transferInputs()[index] || addTransferRow(0);
      input.value = value;
    });
    renderSelectedBuyer();
    renderTradeIn();
    renderCart();
    renderResults();
    updatePaymentPanel();
    updateMixedSummary();
    if (draft.checkoutBusy) {
      App.fire({
        icon: 'warning',
        title: 'Revisa la última venta',
        text: 'La página se cerró mientras se registraba. Mira en el historial de ventas si quedó guardada antes de cobrarla otra vez.',
        confirmButtonText: 'Entendido',
      });
    } else {
      App.toast('Recuperamos la venta que tenías sin terminar.', 'info');
    }
  }

  // -----------------------------------------------------------------------
  // Eventos
  // -----------------------------------------------------------------------
  function selectTab(tab) {
    if (local.tab === tab) return;
    local.tab = tab;
    document.querySelectorAll('[data-pos-tab]').forEach(function (button) {
      const active = button.getAttribute('data-pos-tab') === tab;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    loadOptions().catch(App.showError);
  }

  function bindEvents() {
    App.attachScanner('#pos-scan', scanCode);

    function openPosCamera() {
      App.openCameraScanner(function (code) {
        scanCode(code);
      }, {
        title: 'Ventas · Escanear producto o IMEI',
        targetInput: '#pos-scan'
      }).catch(function (err) {
        console.warn('Camera scanner:', err);
      });
    }

    const camBtn = el('btn-pos-cam');
    if (camBtn) camBtn.addEventListener('click', openPosCamera);
    const camIconBtn = el('btn-pos-cam-icon');
    if (camIconBtn) camIconBtn.addEventListener('click', openPosCamera);

    const mobileCartBtn = el('pos-mobile-cart-btn');
    if (mobileCartBtn) {
      mobileCartBtn.addEventListener('click', function () {
        const cartCard = document.querySelector('.pos-cart-card');
        if (cartCard) cartCard.scrollIntoView({ behavior: 'smooth' });
      });
    }

    el('btn-pos-scan').addEventListener('click', function () {
      const input = el('pos-scan');
      const value = (input.value || '').trim();
      if (!value) {
        input.focus();
        return;
      }
      input.value = '';
      scanCode(value);
    });

    const searchOptions = App.debounce(function () { loadOptions().catch(App.showError); }, 250);
    el('pos-search').addEventListener('input', function (event) {
      local.query = event.target.value.trim();
      searchOptions();
    });

    el('pos-prev').addEventListener('click', function () {
      loadOptions(local.page - 1).catch(App.showError);
    });
    el('pos-next').addEventListener('click', function () {
      loadOptions(local.page + 1).catch(App.showError);
    });

    document.querySelectorAll('[data-pos-tab]').forEach(function (button) {
      button.addEventListener('click', function () {
        selectTab(button.getAttribute('data-pos-tab'));
      });
    });

    el('pos-results').addEventListener('click', function (event) {
      const button = event.target.closest('[data-kind][data-id]');
      if (!button) return;
      const kind = button.getAttribute('data-kind');
      const items = kind === 'device' ? local.devices : local.products;
      const item = items.find(function (row) { return row.id === Number(button.getAttribute('data-id')); });
      if (item) addEntry(kind, item);
      App.focusScanner('#pos-scan');
    });

    el('cart-items').addEventListener('click', function (event) {
      const button = event.target.closest('[data-cart-action]:not([data-cart-action="gift"])');
      if (!button) return;
      const key = button.getAttribute('data-key');
      const action = button.getAttribute('data-cart-action');
      if (action === 'remove') removeRow(key);
      else if (action === 'plus') changeQuantity(key, 1);
      else if (action === 'minus') changeQuantity(key, -1);
    });

    el('cart-items').addEventListener('input', function (event) {
      const input = event.target.closest('[data-cart-action="price"], [data-cart-action="discount"], [data-cart-action="gift-value"]');
      if (!input || input.disabled) return;
      const key = input.getAttribute('data-key');
      const row = local.cart.find(function (item) { return item.key === key; });
      if (!row) return;
      // Mientras el usuario borra para escribir otro valor no se pierde el
      // precio o descuento anterior: se conserva hasta que escriba algo.
      if (input.value === '') return;
      const parsed = App.parseMoney(input.value);
      if (!Number.isFinite(parsed)) return;
      const action = input.getAttribute('data-cart-action');
      if (action === 'price') row.price = parsed;
      else if (action === 'gift-value') row.giftValue = parsed;
      else row.discount = parsed;
      updateTotals();
    });

    el('cart-items').addEventListener('change', function (event) {
      const giftBox = event.target.closest('[data-cart-action="gift"]');
      if (giftBox) {
        setRowGift(giftBox.getAttribute('data-key'), giftBox.checked);
        return;
      }
      const input = event.target.closest('[data-cart-action="price"], [data-cart-action="discount"], [data-cart-action="gift-value"]');
      if (!input || input.disabled) return;
      const row = local.cart.find(function (item) { return item.key === input.getAttribute('data-key'); });
      if (!row) return;
      const action = input.getAttribute('data-cart-action');
      const parsed = App.parseMoney(input.value);
      if (!Number.isFinite(parsed)) {
        const fallback = action === 'price' ? row.price : (action === 'gift-value' ? (row.giftValue !== undefined ? row.giftValue : row.price) : row.discount);
        input.value = App.formatMoneyInput(fallback);
        updateTotals();
        return;
      }
      if (action === 'price') row.price = parsed;
      else if (action === 'gift-value') row.giftValue = parsed;
      else row.discount = parsed;
      if (action === 'discount' && clampRowDiscount(row)) {
        App.toast('El descuento se ajustó al valor del artículo.', 'warning');
      }
      // Al salir del campo se pinta el valor tal como quedó registrado.
      const priceInput = document.querySelector('[data-cart-action="price"][data-key="' + row.key + '"]');
      if (priceInput) priceInput.value = App.formatMoneyInput(row.price);
      const discountInput = document.querySelector('[data-cart-action="discount"][data-key="' + row.key + '"]');
      if (discountInput) discountInput.value = App.formatMoneyInput(row.discount);
      const giftInput = document.querySelector('[data-cart-action="gift-value"][data-key="' + row.key + '"]');
      if (giftInput) giftInput.value = App.formatMoneyInput(row.giftValue !== undefined ? row.giftValue : row.price);
      updateTotals();
    });
    el('cart-payment').addEventListener('change', function () {
      const method = el('cart-payment').value;
      if (method === 'mixto' || method === 'transferencia') {
        resetMixed();
      }
      updatePaymentPanel();
      updateMixedSummary();
    });
    el('btn-add-transfer').addEventListener('click', function () {
      addTransferRow(0);
      updateMixedSummary();
    });
    el('transfer-rows').addEventListener('click', function (event) {
      const button = event.target.closest('[data-transfer-remove]');
      if (!button) return;
      const row = button.closest('.form-group');
      if (row) row.remove();
      if (!transferInputs().length) addTransferRow(0);
      renumberTransfers();
      updateMixedSummary();
    });
    document.querySelectorAll('[data-mixed]').forEach(function (input) {
      input.addEventListener('input', updateMixedSummary);
    });

    const btnAddTradeIn = el('btn-add-trade-in');
    if (btnAddTradeIn) {
      btnAddTradeIn.addEventListener('click', function () {
        openTradeInModal(null);
      });
    }
    const btnEditTradeIn = el('btn-edit-trade-in');
    if (btnEditTradeIn) {
      btnEditTradeIn.addEventListener('click', function () {
        if (local.tradeIn) openTradeInModal(local.tradeIn);
      });
    }
    const btnRemoveTradeIn = el('btn-remove-trade-in');
    if (btnRemoveTradeIn) {
      btnRemoveTradeIn.addEventListener('click', function () {
        local.tradeIn = null;
        renderTradeIn();
        updateTotals();
        App.toast('Retoma removida de la venta.', 'info');
      });
    }

    el('btn-clear-cart').addEventListener('click', function () {
      if (!local.cart.length && !local.layaway) return;
      App.confirm({
        title: '¿Limpiar la venta?',
        text: 'Se quitarán los ítems y el cliente seleccionado.',
        confirmText: 'Sí, limpiar',
        icon: 'question',
      }).then(function (confirmed) {
        if (!confirmed) return;
        local.buyer = null;
        renderSelectedBuyer();
        clearCart(true);
        App.toast('Venta limpia.', 'info');
      });
    });

    el('btn-checkout').addEventListener('click', function () {
      checkout().catch(App.showError);
    });

    el('btn-sales-refresh').addEventListener('click', function () {
      loadOptions().then(function () {
        App.toast('Catálogo actualizado.', 'info');
      }).catch(App.showError);
    });

    el('buyer-search').addEventListener('input', App.debounce(searchBuyers, 300));
    el('buyer-search').addEventListener('focus', function () {
      if (!el('buyer-results').children.length) searchBuyers();
    });
    el('buyer-results').addEventListener('click', function (event) {
      const button = event.target.closest('[data-buyer-id]');
      if (!button) return;
      const id = Number(button.getAttribute('data-buyer-id'));
      App.api('/api/people/' + id).then(function (person) {
        local.buyer = person;
        renderSelectedBuyer();
        el('buyer-results').innerHTML = '';
        el('buyer-search').value = '';
      }).catch(App.showError);
    });
    el('btn-new-buyer').addEventListener('click', newBuyerForm);
  }

  async function onStoreChange() {
    local.cart = [];
    local.tradeIn = null;
    // Los clientes son de cada tienda: el elegido no sirve en la otra.
    local.buyer = null;
    if (local.layaway) clearLayaway();
    renderSelectedBuyer();
    el('buyer-results').innerHTML = '';
    el('buyer-search').value = '';
    local.query = '';
    local.products = [];
    local.devices = [];
    const search = el('pos-search');
    if (search) search.value = '';
    renderTradeIn();
    renderCart();
    el('pos-results').innerHTML = '<p class="result-empty">Cargando catálogo de la tienda…</p>';
    await Promise.all([loadCashStatus(), loadOptions()]);
  }

  document.addEventListener('monster:before-store-switch', function (event) {
    if (local.cart.length || local.tradeIn || local.layaway) event.preventDefault();
  });

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('sales'))) return;
    local.userId = session.user.id;

    let layaway = null;
    const layawayId = new URLSearchParams(window.location.search).get('apartado');
    try {
      if (/^\d+$/.test(layawayId || '')) {
        layaway = await App.api('/api/layaways/' + layawayId);
        App.setStoreId(layaway.store_id);
      }
      await App.initStorePicker('page-store', function () {
        onStoreChange().catch(App.showError);
      }, { allowAll: false });
      bindEvents();
      renderSelectedBuyer();
      renderTradeIn();
      renderCart();
      if (!storeId()) {
        el('pos-results').innerHTML = '<p class="result-empty">No hay una tienda activa disponible para vender. Revisa las tiendas.</p>';
        return;
      }
      if (!layaway) restoreDraft();
      await Promise.all([loadCategories(), loadCashStatus(), loadOptions()]);
      if (layaway) {
        await loadLayaway(layaway);
        restoreDraft();
      }
      App.focusScanner('#pos-scan');
    } catch (error) {
      await App.showError(error);
    }
  }

  window.addEventListener('pagehide', saveDraft);
  // En el celular la app puede cerrarse en segundo plano sin avisar.
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') saveDraft();
  });
  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
