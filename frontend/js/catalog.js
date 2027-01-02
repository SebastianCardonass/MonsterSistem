/* Catálogo: categorías y productos */
(function (window, document) {
  'use strict';

  const App = window.App;
  const local = {
    categories: [],
    products: [],
    laptops: [],
    loading: false,
  };

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const node = el(id);
    if (node) node.textContent = value;
  }

  function storeParam() {
    const storeId = App.currentStoreId();
    return storeId ? 'store_id=' + encodeURIComponent(storeId) : '';
  }

  function withParam(path, extra) {
    const params = [storeParam(), extra].filter(Boolean).join('&');
    return params ? path + '?' + params : path;
  }

  function activeCategories() {
    return local.categories.filter(function (category) {
      return category.is_active;
    });
  }

  function categoryOptions(selectedId) {
    return activeCategories().map(function (category) {
      const selected = Number(selectedId) === category.id ? ' selected' : '';
      return '<option value="' + category.id + '"' + selected + '>' +
        App.escapeHtml(category.name) + '</option>';
    }).join('');
  }

  function fillFilters() {
    const select = el('catalog-category-filter');
    if (!select) return;
    const current = select.value;
    const options = ['<option value="">Todas</option>'];
    local.categories.forEach(function (category) {
      const suffix = category.is_active ? '' : ' (inactiva)';
      options.push(
        '<option value="' + category.id + '">' +
        App.escapeHtml(category.name + suffix) + '</option>'
      );
    });
    select.innerHTML = options.join('');
    if (current) select.value = current;
  }

  function stockBadge(product) {
    const stock = product.stock && product.stock.quantity !== undefined
      ? product.stock.quantity
      : product.stock_total;
    const quantity = Number(stock || 0);
    const min = product.stock && product.stock.min_quantity ? product.stock.min_quantity : 0;
    const low = product.low_stock || (min > 0 && quantity <= min);
    const cls = quantity <= 0 ? 'badge-danger' : (low ? 'badge-warning' : 'badge-active');
    const hint = min > 0 ? '<br><span class="cell-muted">mín. ' + min + '</span>' : '';
    return '<span class="badge ' + cls + '">' + quantity + ' uds.</span>' + hint;
  }

  function renderCategories() {
    const tbody = el('categories-tbody');
    if (!tbody) return;
    setText('categories-count', local.categories.length + ' categorías');
    setText('stat-categories', String(local.categories.filter(function (category) {
      return category.is_active;
    }).length));

    if (!local.categories.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="empty-state"><strong>Sin categorías</strong>Crea la primera categoría para organizar el catálogo.</td></tr>';
      return;
    }

    tbody.innerHTML = local.categories.map(function (category) {
      const attrs = [];
      if (category.has_battery) attrs.push('Batería');
      if (category.has_memory) attrs.push('Memoria');
      const status = category.is_active
        ? '<span class="badge badge-active">Activa</span>'
        : '<span class="badge badge-inactive">Inactiva</span>';
      return [
        '<tr>',
        '<td><strong>' + App.escapeHtml(category.name) + '</strong>' +
          (category.description ? '<br><span class="cell-muted">' + App.escapeHtml(category.description) + '</span>' : '') +
          '</td>',
        '<td>' + App.escapeHtml(App.controlTypeLabel(category.control_type)) + '</td>',
        '<td>' + (category.allows_used ? '<span class="badge badge-info">Permite</span>' : '<span class="cell-muted">No</span>') + '</td>',
        '<td>' + (attrs.length ? App.escapeHtml(attrs.join(' · ')) : '<span class="cell-muted">—</span>') + '</td>',
        '<td>' + Number(category.product_count || 0) + '</td>',
        '<td>' + Number(category.device_count || 0) + '</td>',
        '<td>' + status + '</td>',
        '<td><div class="table-actions">' +
          '<button class="btn btn-ghost btn-sm" type="button" data-action="edit-category" data-id="' + category.id + '">Editar</button>' +
          '<button class="btn btn-danger btn-sm" type="button" data-action="delete-category" data-id="' + category.id + '">Eliminar</button>' +
        '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  function renderProducts() {
    const tbody = el('products-tbody');
    if (!tbody) return;
    setText('products-count', local.products.length + ' productos');
    setText('stat-products', String(local.products.length));
    setText('stat-low-stock', String(local.products.filter(function (product) {
      return product.low_stock;
    }).length));

    if (!local.products.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="empty-state"><strong>Sin productos</strong>Crea un producto o ajusta los filtros.</td></tr>';
      return;
    }

    tbody.innerHTML = local.products.map(function (product) {
      const status = product.is_active
        ? '<span class="badge badge-active">Activo</span>'
        : '<span class="badge badge-inactive">Inactivo</span>';
      return [
        '<tr>',
        '<td data-label="Producto"><strong>' + App.escapeHtml(product.name) + '</strong>' +
          (product.brand ? '<br><span class="cell-muted">' + App.escapeHtml(product.brand) + '</span>' : '') +
          '</td>',
        '<td data-label="Categoría">' + App.escapeHtml(product.category_name || '—') + '</td>',
        '<td data-label="SKU / Código"><span class="mono">' + App.escapeHtml(product.sku) + '</span>' +
          '<br><span class="cell-muted mono">' + App.escapeHtml(product.barcode) + '</span></td>',
        '<td data-label="Precio" class="text-right">' + App.formatMoney(product.suggested_price) + '</td>',
        '<td data-label="Costo" class="text-right">' + App.formatMoney(product.cost) + '</td>',
        '<td data-label="Stock" class="text-right">' + stockBadge(product) + '</td>',
        '<td data-label="Estado">' + status + '</td>',
        '<td data-label="Acciones"><div class="table-actions">' +
          '<button class="btn btn-ghost btn-sm" type="button" data-action="edit-product" data-id="' + product.id + '">Editar</button>' +
          (App.isAdmin() ? '<button class="btn btn-ghost btn-sm" type="button" data-action="stock-product" data-id="' + product.id + '">Cambiar stock</button>' : '') +
          '<a class="btn btn-ghost btn-sm" href="/etiquetas?product=' + product.id + '">Etiqueta</a>' +
          (App.isAdmin() ? '<button class="btn btn-danger btn-sm" type="button" data-action="delete-product" data-id="' + product.id + '">Eliminar</button>' : '') +
        '</div></td>',
        '</tr>',
      ].join('');
    }).join('');
  }

  async function loadCategories() {
    const raw = await App.api('/api/catalog/categories?include_inactive=1');
    local.categories = Array.isArray(raw) ? raw : [];
    fillFilters();
    renderCategories();
  }

  async function loadProducts() {
    if (local.loading) return;
    local.loading = true;
    try {
      const params = [];
      if (storeParam()) params.push(storeParam());
      const search = (el('catalog-search') || {}).value || '';
      const category = (el('catalog-category-filter') || {}).value || '';
      if (search.trim()) params.push('search=' + encodeURIComponent(search.trim()));
      if (category) params.push('category_id=' + encodeURIComponent(category));
      if (el('catalog-low-stock') && el('catalog-low-stock').checked) params.push('low_stock=1');
      if (el('catalog-include-inactive') && el('catalog-include-inactive').checked) params.push('include_inactive=1');
      const path = '/api/catalog/products' + (params.length ? '?' + params.join('&') : '');
      local.products = await App.api(path);
      renderProducts();
    } finally {
      local.loading = false;
    }
  }

  async function reloadAll() {
    await loadCategories();
    await loadProducts();
    await loadLaptops();
  }

  function categoryForm(category) {
    const editing = !!category;
    return App.formFire({
      title: editing ? 'Editar categoría' : 'Nueva categoría',
      html: [
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label for="cat-name">Nombre <span class="required">*</span></label>',
        '    <input type="text" id="cat-name" maxlength="100" value="' + App.escapeHtml(category ? category.name : '') + '">',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label for="cat-description">Descripción</label>',
        '    <textarea id="cat-description" maxlength="1000">' + App.escapeHtml(category ? category.description || '' : '') + '</textarea>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="cat-control">Control de inventario</label>',
        '    <select id="cat-control">',
        '      <option value="por_cantidad"' + (category && category.control_type === 'por_cantidad' ? ' selected' : '') + '>Por cantidad</option>',
        '      <option value="serializado"' + (category && category.control_type === 'serializado' ? ' selected' : '') + '>Serializado (IMEI)</option>',
        '    </select>',
        '    <span class="form-hint">No se puede cambiar si la categoría ya tiene productos o equipos.</span>',
        '  </div>',
        '  <div class="form-group">',
        '    <label>Opciones</label>',
        '    <label class="checkbox-row"><input type="checkbox" id="cat-used"' + (category && category.allows_used ? ' checked' : '') + '><span>Permite equipos usados</span></label>',
        '    <label class="checkbox-row"><input type="checkbox" id="cat-battery"' + (category && category.has_battery ? ' checked' : '') + '><span>Controla batería</span></label>',
        '    <label class="checkbox-row"><input type="checkbox" id="cat-memory"' + (category && category.has_memory ? ' checked' : '') + '><span>Controla memoria</span></label>',
        '    <label class="checkbox-row"><input type="checkbox" id="cat-active"' + (!category || category.is_active ? ' checked' : '') + '><span>Activa</span></label>',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Guardar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const camBtn = el('btn-prod-barcode-cam');
        if (camBtn) {
          camBtn.addEventListener('click', function () {
            App.openCameraScanner(function (code) {
              const barcodeInput = el('prod-barcode');
              if (barcodeInput) barcodeInput.value = code;
            }, { title: 'Catálogo · Escanear código de barras' }).catch(function (err) {
              console.warn('Camera scanner:', err);
            });
          });
        }
      },
      preConfirm: function () {
        const name = (el('cat-name').value || '').trim();
        if (name.length < 2) {
          window.Swal.showValidationMessage('Escribe un nombre de al menos 2 caracteres.');
          return false;
        }
        return {
          name: name,
          description: (el('cat-description').value || '').trim(),
          control_type: el('cat-control').value,
          allows_used: el('cat-used').checked,
          has_battery: el('cat-battery').checked,
          has_memory: el('cat-memory').checked,
          is_active: el('cat-active').checked,
        };
      },
    }, function (value) {
      if (editing) {
        return App.api('/api/catalog/categories/' + category.id, { method: 'PUT', body: value });
      } else {
        return App.api('/api/catalog/categories', { method: 'POST', body: value });
      }
    }).then(async function (result) {
      if (!result.isConfirmed) return;
      try {
        App.toast(editing ? 'Categoría actualizada.' : 'Categoría creada.');
        await reloadAll();
      } catch (error) {
        App.closeLoading();
        await App.showError(error);
      }
    });
  }

  function productForm(product) {
    const editing = !!product;
    const attributes = product && product.attributes
      ? JSON.stringify(product.attributes, null, 2)
      : '{}';
    return App.formFire({
      title: editing ? 'Editar producto' : 'Nuevo producto',
      width: 720,
      html: [
        '<div class="form-grid">',
        '  <div class="form-group span-2">',
        '    <label for="prod-name">Nombre <span class="required">*</span></label>',
        '    <input type="text" id="prod-name" maxlength="150" value="' + App.escapeHtml(product ? product.name : '') + '">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="prod-brand">Marca</label>',
        '    <input type="text" id="prod-brand" maxlength="80" value="' + App.escapeHtml(product ? product.brand || '' : '') + '">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="prod-category">Categoría <span class="required">*</span></label>',
        '    <select id="prod-category">' + categoryOptions(product ? product.category_id : null) + '</select>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="prod-sku">SKU <span class="required">*</span></label>',
        '    <input type="text" id="prod-sku" maxlength="60" value="' + App.escapeHtml(product ? product.sku : '') + '">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="prod-barcode">Código de barras <span class="required">*</span></label>',
        '    <div class="input-with-cam">',
        '      <input type="text" id="prod-barcode" maxlength="60" value="' + App.escapeHtml(product ? product.barcode : '') + '">',
        '      <button class="btn-cam-trigger" id="btn-prod-barcode-cam" type="button" aria-label="Escanear código con cámara" title="Escanear código con cámara">',
        '        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h4l2-3h4l2 3h4a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/><circle cx="12" cy="13" r="4"/></svg>',
        '      </button>',
        '    </div>',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="prod-price">Precio de venta</label>',
        '    <input type="number" id="prod-price" min="0" step="0.01" value="' + (product ? product.suggested_price : 0) + '">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="prod-cost">Costo</label>',
        '    <input type="number" id="prod-cost" min="0" step="0.01" value="' + (product ? product.cost : 0) + '">',
        '  </div>',
        editing ? '' : [
        '  <div class="form-group">',
        '    <label for="prod-initial">Stock inicial</label>',
        '    <input type="number" id="prod-initial" min="0" step="1" value="0">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="prod-min">Stock mínimo</label>',
        '    <input type="number" id="prod-min" min="0" step="1" value="0">',
        '    <span class="form-hint">Se aplica a la tienda seleccionada.</span>',
        '  </div>',
        App.isSuper() ? [
        '  <div class="form-group span-2">',
        '    <label class="checkbox-row"><input type="checkbox" id="prod-skip-expense"><span>No registrar el stock inicial como gasto</span></label>',
        '    <span class="form-hint">Las unidades entran al inventario, pero su costo no se descuenta del plante de accesorios.</span>',
        '  </div>',
        ].join('') : '',
        ].join(''),
        '  <div class="form-group span-2">',
        '    <label for="prod-attributes">Atributos (JSON)</label>',
        '    <textarea id="prod-attributes" maxlength="8000" spellcheck="false">' + App.escapeHtml(attributes) + '</textarea>',
        '  </div>',
        '  <div class="form-group span-2">',
        '    <label class="checkbox-row"><input type="checkbox" id="prod-active"' + (!product || product.is_active ? ' checked' : '') + '><span>Producto activo</span></label>',
        '  </div>',
        '</div>',
        editing ? '<p class="form-hint">Las existencias se cambian con el botón Cambiar stock del producto.</p>' : '',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Guardar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        const camBtn = el('btn-prod-barcode-cam');
        if (camBtn) {
          camBtn.addEventListener('click', function () {
            App.openCameraScanner(function (code) {
              const barcodeInput = el('prod-barcode');
              if (barcodeInput) barcodeInput.value = code;
            }, { title: 'Catálogo · Escanear código de barras' }).catch(function (err) {
              console.warn('Camera scanner:', err);
            });
          });
        }
      },
      preConfirm: function () {
        const name = (el('prod-name').value || '').trim();
        const sku = (el('prod-sku').value || '').trim();
        const barcode = (el('prod-barcode').value || '').trim();
        if (name.length < 2) {
          window.Swal.showValidationMessage('Escribe el nombre del producto.');
          return false;
        }
        if (!el('prod-category').value) {
          window.Swal.showValidationMessage('Selecciona una categoría activa.');
          return false;
        }
        if (!sku) {
          window.Swal.showValidationMessage('Escribe el SKU.');
          return false;
        }
        if (!barcode) {
          window.Swal.showValidationMessage('Escribe el código de barras.');
          return false;
        }
        let attrs;
        try {
          attrs = JSON.parse(el('prod-attributes').value || '{}');
        } catch (error) {
          window.Swal.showValidationMessage('Los atributos deben ser un JSON válido.');
          return false;
        }
        if (!attrs || typeof attrs !== 'object' || Array.isArray(attrs)) {
          window.Swal.showValidationMessage('Los atributos deben ser un objeto JSON.');
          return false;
        }
        const body = {
          category_id: Number(el('prod-category').value),
          name: name,
          brand: (el('prod-brand').value || '').trim(),
          sku: sku,
          barcode: barcode,
          suggested_price: Number(el('prod-price').value || 0),
          cost: Number(el('prod-cost').value || 0),
          attributes: attrs,
          is_active: el('prod-active').checked,
        };
        if (!editing) {
          body.initial_stock = Number(el('prod-initial').value || 0);
          body.min_quantity = Number(el('prod-min').value || 0);
          if (el('prod-skip-expense')) body.skip_expense = el('prod-skip-expense').checked;
          if ((body.initial_stock > 0 || body.min_quantity > 0) && !App.currentStoreId()) {
            window.Swal.showValidationMessage('Selecciona una tienda arriba para cargar existencias iniciales.');
            return false;
          }
          if (App.currentStoreId()) body.stock_store_id = App.currentStoreId();
        }
        return body;
      },
    }, function (value) {
      if (editing) {
        return App.api('/api/catalog/products/' + product.id, { method: 'PUT', body: value });
      } else {
        return App.api('/api/catalog/products', { method: 'POST', body: value });
      }
    }).then(async function (result) {
      if (!result.isConfirmed) return;
      try {
        const saved = result.saved;
        await reloadAll();
        if (editing) {
          App.toast('Producto actualizado.');
          return;
        }
        const prompt = await App.fire({
          icon: 'success',
          title: 'Producto creado',
          html: '<p>' + App.escapeHtml(saved.name) + '</p>' +
            '<p class="small muted">SKU ' + App.escapeHtml(saved.sku) + '</p>',
          showCancelButton: true,
          confirmButtonText: 'Imprimir etiqueta',
          cancelButtonText: 'Cerrar',
          reverseButtons: true,
        });
        if (prompt.isConfirmed) {
          window.location.href = '/etiquetas?product=' + saved.id;
        }
      } catch (error) {
        App.closeLoading();
        await App.showError(error);
      }
    });
  }

  /* Fija la cantidad total del producto en la tienda activa. */
  function stockForm(product) {
    const storeId = App.currentStoreId();
    if (!storeId) {
      App.fire({ icon: 'info', title: 'Selecciona una tienda', text: 'Elige arriba la tienda en la que vas a cambiar el stock.' });
      return;
    }
    const current = Number(product.stock ? product.stock.quantity : product.stock_total) || 0;
    App.formFire({
      title: 'Cambiar stock',
      html: [
        '<p class="small muted">' + App.escapeHtml(product.name) + '</p>',
        '<div class="form-group">',
        '  <label for="stock-quantity">Cantidad total en la tienda</label>',
        '  <input type="number" id="stock-quantity" min="0" max="100000" step="1" inputmode="numeric" value="' + current + '">',
        '  <span class="form-hint">Actual: ' + current + ' unidades.</span>',
        '</div>',
        '<div class="form-group">',
        '  <label for="stock-reason">Motivo <span class="required">*</span></label>',
        '  <input type="text" id="stock-reason" maxlength="300" value="Ajuste desde Catálogo">',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Guardar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        el('stock-quantity').select();
      },
      preConfirm: function () {
        const raw = el('stock-quantity').value.trim();
        const quantity = Number(raw);
        const reason = el('stock-reason').value.trim();
        if (!raw || !Number.isInteger(quantity) || quantity < 0 || quantity > 100000) {
          window.Swal.showValidationMessage('Escribe una cantidad válida.');
          return false;
        }
        if (quantity === current) {
          window.Swal.showValidationMessage('La cantidad es igual a la actual.');
          return false;
        }
        if (reason.length < 3) {
          window.Swal.showValidationMessage('Escribe el motivo del cambio.');
          return false;
        }
        return {
          store_id: storeId,
          catalog_product_id: product.id,
          movement_type: 'ajuste',
          quantity: quantity,
          reason: reason,
        };
      },
    }, function (value) {
      return App.api('/api/inventory/adjust', { method: 'POST', body: value });
    }).then(async function (result) {
      if (!result.isConfirmed) return;
      try {
        App.toast('Stock actualizado.');
        await loadProducts();
      } catch (error) {
        App.closeLoading();
        await App.showError(error);
      }
    });
  }

  async function deleteCategory(category) {
    const confirmed = await App.confirm({
      title: '¿Eliminar categoría?',
      text: 'Solo se puede eliminar si no tiene productos ni dispositivos.',
      confirmText: 'Sí, eliminar',
      icon: 'warning',
    });
    if (!confirmed) return;
    App.loading('Eliminando…');
    try {
      await App.api('/api/catalog/categories/' + category.id, { method: 'DELETE' });
      App.closeLoading();
      App.toast('Categoría eliminada.');
      await reloadAll();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  async function deleteProduct(product) {
    const confirmed = await App.confirm({
      title: '¿Eliminar producto?',
      text: 'Solo se puede eliminar si no tiene existencias en ninguna tienda.',
      confirmText: 'Sí, eliminar',
      icon: 'warning',
    });
    if (!confirmed) return;
    App.loading('Eliminando…');
    try {
      await App.api('/api/catalog/products/' + product.id, { method: 'DELETE' });
      App.closeLoading();
      App.toast('Producto eliminado.');
      await reloadAll();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  function findById(collection, id) {
    return collection.find(function (item) {
      return item.id === Number(id);
    });
  }

  // ------------------------------------------------------------------
  // Marcas y modelos de portátiles, editables desde el sistema
  // ------------------------------------------------------------------
  function laptopBrands() {
    return local.laptops.filter(function (row) {
      return row.option_type === 'brand' && row.is_active;
    }).map(function (row) {
      return row.name;
    });
  }

  function renderLaptops() {
    const body = el('laptop-tbody');
    if (!body) return;
    if (!local.laptops.length) {
      body.innerHTML = '<tr><td colspan="5" class="empty-state">' +
        '<strong>Sin marcas de portátiles</strong>' +
        '<p>Agrega la marca y sus modelos: aparecerán en Inventario y Compras al elegir una categoría de portátil.</p>' +
        '</td></tr>';
      return;
    }
    body.innerHTML = local.laptops.map(function (row) {
      const isBrand = row.option_type === 'brand';
      return '<tr>' +
        '<td>' + (isBrand ? 'Marca' : 'Modelo') + '</td>' +
        '<td><strong>' + App.escapeHtml(isBrand ? row.name : row.brand || '—') + '</strong></td>' +
        '<td>' + App.escapeHtml(isBrand ? '—' : row.name) + '</td>' +
        '<td><span class="badge ' + (row.is_active ? 'badge-active' : 'badge-inactive') + '">' +
          (row.is_active ? 'Activa' : 'Inactiva') + '</span></td>' +
        '<td><div class="table-actions">' +
          '<button class="btn btn-ghost btn-sm" type="button" data-action="edit-laptop" data-id="' + row.id + '">Editar</button>' +
          (isBrand
            ? '<button class="btn btn-ghost btn-sm" type="button" data-action="add-laptop-model" data-brand="' +
              App.escapeHtml(row.name) + '">Modelo</button>'
            : '') +
          '<button class="btn btn-danger btn-sm" type="button" data-action="del-laptop" data-id="' + row.id + '">Eliminar</button>' +
        '</div></td>' +
        '</tr>';
    }).join('');
  }

  async function loadLaptops() {
    if (!el('laptop-tbody') || !App.isAdmin()) return;
    try {
      const payload = await App.api('/api/device-catalog/options?kind=laptop&include_inactive=1');
      local.laptops = (payload && payload.options) || [];
      renderLaptops();
    } catch (error) {
      if (error.status === 403) {
        const panel = el('laptop-catalog');
        if (panel) panel.hidden = true;
        return;
      }
      throw error;
    }
  }

  function laptopBrandOptions(selected) {
    const names = laptopBrands();
    const parts = ['<option value="">Selecciona la marca</option>'];
    names.forEach(function (name) {
      parts.push(
        '<option value="' + App.escapeHtml(name) + '"' + (name === selected ? ' selected' : '') + '>' +
        App.escapeHtml(name) + '</option>'
      );
    });
    const keepOwn = selected && names.indexOf(selected) === -1;
    parts.push(
      '<option value="__new__"' + (keepOwn ? ' selected' : '') + '>Otra marca…</option>'
    );
    return parts.join('');
  }

  function laptopForm(option, presetType, presetBrand) {
    const editing = !!option;
    const type = editing ? option.option_type : (presetType || 'brand');
    const brand = editing ? (option.brand || '') : (presetBrand || '');
    return App.formFire({
      title: editing
        ? (option.option_type === 'brand' ? 'Editar marca' : 'Editar modelo')
        : (type === 'brand' ? 'Nueva marca de portátil' : 'Nuevo modelo de portátil'),
      html: [
        '<div class="form-grid">',
        '  <div class="form-group">',
        '    <label for="lp-type">Tipo</label>',
        '    <select id="lp-type"' + (editing ? ' disabled' : '') + '>',
        '      <option value="brand"' + (type === 'brand' ? ' selected' : '') + '>Marca</option>',
        '      <option value="model"' + (type === 'model' ? ' selected' : '') + '>Modelo</option>',
        '    </select>',
        '  </div>',
        '  <div class="form-group" id="lp-brand-group"' + (type === 'model' ? '' : ' hidden') + '>',
        '    <label for="lp-brand">Marca <span class="required">*</span></label>',
        '    <select id="lp-brand">' + laptopBrandOptions(brand) + '</select>',
        '    <input type="text" id="lp-brand-new" maxlength="80" placeholder="Escribe la marca"' +
          (brand && laptopBrands().indexOf(brand) === -1 ? '' : ' hidden') + ' value="' +
          App.escapeHtml(brand && laptopBrands().indexOf(brand) === -1 ? brand : '') + '">',
        '  </div>',
        '  <div class="form-group">',
        '    <label for="lp-name"><span id="lp-name-label">' + (type === 'brand' ? 'Marca' : 'Modelo') + '</span> <span class="required">*</span></label>',
        '    <input type="text" id="lp-name" maxlength="120" value="' + App.escapeHtml(option ? option.name : '') + '">',
        '  </div>',
        '  <div class="form-group">',
        '    <label class="checkbox-row"><input type="checkbox" id="lp-active"' +
          (!editing || option.is_active ? ' checked' : '') + '><span>Disponible para registrar equipos</span></label>',
        '  </div>',
        '</div>',
      ].join(''),
      showCancelButton: true,
      confirmButtonText: 'Guardar',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      focusConfirm: false,
      didOpen: function () {
        el('lp-type').addEventListener('change', function () {
          const isModel = el('lp-type').value === 'model';
          el('lp-brand-group').hidden = !isModel;
          const label = el('lp-name-label');
          if (label) label.textContent = isModel ? 'Modelo' : 'Marca';
        });
        el('lp-brand').addEventListener('change', function () {
          const isNew = el('lp-brand').value === '__new__';
          el('lp-brand-new').hidden = !isNew;
          if (isNew) el('lp-brand-new').focus();
        });
      },
      preConfirm: function () {
        const kindOption = el('lp-type').value;
        const name = (el('lp-name').value || '').trim();
        if (name.length < 2) {
          window.Swal.showValidationMessage('Escribe el nombre con al menos 2 caracteres.');
          return false;
        }
        const payload = {
          kind: 'laptop',
          option_type: kindOption,
          name: name,
          is_active: el('lp-active').checked,
        };
        if (kindOption === 'model') {
          const chosen = el('lp-brand').value === '__new__'
            ? (el('lp-brand-new').value || '').trim()
            : el('lp-brand').value;
          if (!chosen) {
            window.Swal.showValidationMessage('Indica la marca del modelo.');
            return false;
          }
          payload.brand = chosen;
        }
        return payload;
      },
    }, function (value) {
      if (editing) {
        return App.api('/api/device-catalog/options/' + option.id, { method: 'PUT', body: value });
      } else {
        return App.api('/api/device-catalog/options', { method: 'POST', body: value });
      }
    }).then(async function (result) {
      if (!result.isConfirmed) return;
      try {
        App.toast('Catálogo actualizado.');
        await loadLaptops();
      } catch (error) {
        App.closeLoading();
        await App.showError(error);
      }
    });
  }

  async function deleteLaptopOption(option) {
    const confirmed = await App.confirm({
      title: option.option_type === 'brand' ? '¿Eliminar marca?' : '¿Eliminar modelo?',
      text: 'Los equipos ya registrados conservan su marca y modelo; solo deja de aparecer en las listas.',
      confirmText: 'Sí, eliminar',
      icon: 'warning',
    });
    if (!confirmed) return;
    App.loading('Eliminando…');
    try {
      await App.api('/api/device-catalog/options/' + option.id, { method: 'DELETE' });
      App.closeLoading();
      App.toast('Opción eliminada.');
      await loadLaptops();
    } catch (error) {
      App.closeLoading();
      await App.showError(error);
    }
  }

  function bindEvents() {
    el('btn-catalog-refresh').addEventListener('click', function () {
      reloadAll().catch(App.showError);
    });
    el('btn-new-category').addEventListener('click', function () {
      categoryForm(null);
    });
    el('btn-new-product').addEventListener('click', function () {
      if (!activeCategories().length) {
        App.fire({
          icon: 'info',
          title: 'Primero crea una categoría',
          text: 'Los productos necesitan una categoría activa.',
        });
        return;
      }
      productForm(null);
    });

    if (el('catalog-search')) {
      el('catalog-search').addEventListener('input', App.debounce(function () {
        loadProducts().catch(App.showError);
      }, 350));
    }
    const searchCamBtn = el('btn-catalog-search-cam');
    if (searchCamBtn) {
      searchCamBtn.addEventListener('click', function () {
        App.openCameraScanner(function (code) {
          const input = el('catalog-search');
          if (input) {
            input.value = code;
            loadProducts().catch(App.showError);
          }
        }, { title: 'Catálogo · Buscar por código de barras' }).catch(function (err) {
          console.warn('Camera scanner:', err);
        });
      });
    }
    if (el('catalog-category-filter')) {
      el('catalog-category-filter').addEventListener('change', function () {
        loadProducts().catch(App.showError);
      });
    }
    ['catalog-low-stock', 'catalog-include-inactive'].forEach(function (id) {
      if (el(id)) {
        el(id).addEventListener('change', function () {
          loadProducts().catch(App.showError);
        });
      }
    });

    el('categories-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const category = findById(local.categories, button.getAttribute('data-id'));
      if (!category) return;
      if (button.getAttribute('data-action') === 'edit-category') categoryForm(category);
      else deleteCategory(category);
    });

    el('products-tbody').addEventListener('click', function (event) {
      const button = event.target.closest('button[data-action]');
      if (!button) return;
      const product = findById(local.products, button.getAttribute('data-id'));
      if (!product) return;
      if (button.getAttribute('data-action') === 'edit-product') productForm(product);
      else if (button.getAttribute('data-action') === 'stock-product') stockForm(product);
      else deleteProduct(product);
    });

    if (el('btn-new-laptop-brand')) {
      el('btn-new-laptop-brand').addEventListener('click', function () {
        laptopForm(null, 'brand', '');
      });
    }
    if (el('btn-new-laptop-model')) {
      el('btn-new-laptop-model').addEventListener('click', function () {
        if (!laptopBrands().length) {
          App.fire({
            icon: 'info',
            title: 'Primero crea la marca',
            text: 'Los modelos de portátil necesitan una marca registrada.',
          });
          return;
        }
        laptopForm(null, 'model', '');
      });
    }
    if (el('laptop-tbody')) {
      el('laptop-tbody').addEventListener('click', function (event) {
        const button = event.target.closest('button[data-action]');
        if (!button) return;
        if (button.getAttribute('data-action') === 'add-laptop-model') {
          laptopForm(null, 'model', button.getAttribute('data-brand') || '');
          return;
        }
        const option = findById(local.laptops, button.getAttribute('data-id'));
        if (!option) return;
        if (button.getAttribute('data-action') === 'edit-laptop') laptopForm(option, null, '');
        else deleteLaptopOption(option);
      });
    }
  }

  async function boot() {
    const session = await App.initShell();
    if (!session) return;
    if (!(await App.guard('catalog'))) return;

    try {
      await App.initStorePicker('page-store', function () {
        reloadAll().catch(App.showError);
      });
      bindEvents();
      await reloadAll();
    } catch (error) {
      await App.showError(error);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})(window, document);
