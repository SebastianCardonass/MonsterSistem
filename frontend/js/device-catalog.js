/* Catálogo de marcas, modelos y colores para registrar equipos.
   Los modelos dependen del tipo (teléfono, tablet, reloj) que se deduce
   del nombre de la categoría seleccionada.
   Actualizado: 1 de noviembre de 2026. */
(function (window) {
  'use strict';

  const OTHER = '__other';

  const BRANDS = [
    {
      name: 'Apple',
      aliases: ['iPhone'],
      colors: ['Naranja cósmico', 'Azul profundo', 'Titanio negro', 'Titanio blanco', 'Titanio natural', 'Titanio desierto', 'Medianoche', 'Estelar', 'Lavanda', 'Salvia', 'Azul niebla', 'Azul', 'Rosa', 'Amarillo', 'Verde', 'Púrpura', 'Plata', 'Grafito', 'Rojo', 'Negro', 'Blanco'],
      models: {
        phone: ['iPhone 18 Pro Max', 'iPhone 18 Pro', 'iPhone Duo', 'iPhone 17 Pro Max', 'iPhone 17 Pro', 'iPhone Air', 'iPhone 17', 'iPhone 17e', 'iPhone 16 Pro Max', 'iPhone 16 Pro', 'iPhone 16 Plus', 'iPhone 16', 'iPhone 16e', 'iPhone 15 Pro Max', 'iPhone 15 Pro', 'iPhone 15 Plus', 'iPhone 15', 'iPhone 14 Pro Max', 'iPhone 14 Pro', 'iPhone 14 Plus', 'iPhone 14', 'iPhone 13 Pro Max', 'iPhone 13 Pro', 'iPhone 13', 'iPhone 13 mini', 'iPhone 12 Pro Max', 'iPhone 12 Pro', 'iPhone 12', 'iPhone 12 mini', 'iPhone 11 Pro Max', 'iPhone 11 Pro', 'iPhone 11', 'iPhone XR', 'iPhone XS Max', 'iPhone XS', 'iPhone X', 'iPhone SE (3.ª gen)', 'iPhone SE (2.ª gen)', 'iPhone 8 Plus', 'iPhone 8', 'iPhone 7 Plus', 'iPhone 7'],
        tablet: ['iPad Pro 13" (M5)', 'iPad Pro 11" (M5)', 'iPad Air 13" (M4)', 'iPad Air 11" (M4)', 'iPad mini (A20 Pro)', 'iPad (A16, 11.ª gen)', 'iPad Pro 13" (M4)', 'iPad Pro 11" (M4)', 'iPad Air 13" (M2)', 'iPad Air 11" (M2)', 'iPad mini (6.ª gen)', 'iPad (10.ª gen)', 'iPad (9.ª gen)'],
        watch: ['Apple Watch Ultra 4', 'Apple Watch Series 12', 'Apple Watch SE 3', 'Apple Watch Ultra 3', 'Apple Watch Series 11', 'Apple Watch Ultra 2', 'Apple Watch Series 10', 'Apple Watch Series 9', 'Apple Watch SE (2.ª gen)'],
      },
    },
    {
      name: 'Samsung',
      aliases: ['Galaxy'],
      colors: ['Negro', 'Gris', 'Grafito', 'Plata', 'Blanco', 'Verde', 'Sombra verde', 'Violeta', 'Lavanda', 'Azul', 'Rosa', 'Amarillo', 'Menta', 'Pistacho', 'Crema', 'Titanio'],
      models: {
        phone: ['Galaxy S26 Ultra', 'Galaxy S26+', 'Galaxy S26', 'Galaxy Z Fold8 Ultra', 'Galaxy Z Fold8', 'Galaxy Z Flip8', 'Galaxy S25 Ultra', 'Galaxy S25+', 'Galaxy S25', 'Galaxy Z Fold7', 'Galaxy Z Flip7', 'Galaxy S24 Ultra', 'Galaxy S24+', 'Galaxy S24', 'Galaxy S23 Ultra', 'Galaxy S23+', 'Galaxy S23', 'Galaxy S22 Ultra', 'Galaxy S21 FE', 'Galaxy A56', 'Galaxy A55', 'Galaxy A36', 'Galaxy A35', 'Galaxy A26', 'Galaxy A25', 'Galaxy A16', 'Galaxy A15', 'Galaxy A05', 'Galaxy M34', 'Galaxy Note 20 Ultra'],
        tablet: ['Galaxy Tab S10 Ultra', 'Galaxy Tab S10+', 'Galaxy Tab S10', 'Galaxy Tab S10 FE', 'Galaxy Tab S9 Ultra', 'Galaxy Tab S9+', 'Galaxy Tab S9', 'Galaxy Tab S9 FE', 'Galaxy Tab A9+', 'Galaxy Tab A9', 'Galaxy Tab A8', 'Galaxy Tab A7 Lite', 'Galaxy Tab S6 Lite'],
        watch: ['Galaxy Watch8', 'Galaxy Watch8 Classic', 'Galaxy Watch Ultra', 'Galaxy Watch7', 'Galaxy Watch6', 'Galaxy Watch6 Classic', 'Galaxy Watch FE'],
      },
    },
    {
      name: 'Xiaomi',
      aliases: ['Redmi', 'POCO', 'Poco'],
      colors: ['Negro', 'Blanco', 'Azul', 'Verde', 'Gris', 'Plata', 'Dorado', 'Púrpura', 'Grafito'],
      models: {
        phone: ['Xiaomi 17 Ultra', 'Xiaomi 17 Pro Max', 'Xiaomi 17 Pro', 'Xiaomi 17', 'Xiaomi 15 Ultra', 'Xiaomi 15', 'Xiaomi 14 Ultra', 'Xiaomi 14', 'Redmi Note 17 Pro+', 'Redmi Note 17 Pro', 'Redmi Note 17', 'Redmi Note 15 Pro+', 'Redmi Note 15 Pro', 'Redmi Note 15', 'Redmi Note 14 Pro', 'Redmi Note 14', 'Redmi 15C', 'Redmi 14C', 'Redmi 13C', 'Redmi A5', 'Redmi A3', 'POCO F8 Ultra', 'POCO F7 Pro', 'POCO F7', 'POCO X7 Pro', 'POCO X7', 'POCO M7 Pro', 'POCO C75'],
        tablet: ['Xiaomi Pad 8 Pro', 'Xiaomi Pad 8', 'Xiaomi Pad 7 Pro', 'Xiaomi Pad 7', 'REDMI Pad 2', 'REDMI Pad 2 9.7', 'POCO Pad X1', 'POCO Pad C1', 'Redmi Pad SE'],
        watch: ['Xiaomi Watch S4', 'Xiaomi Watch 2', 'Redmi Watch 5', 'Redmi Watch 5 Lite', 'Xiaomi Smart Band 10'],
      },
    },
    {
      name: 'Motorola',
      aliases: ['Moto'],
      colors: ['Negro', 'Azul', 'Gris', 'Verde', 'Blanco', 'Rosa', 'Magenta', 'Plata'],
      models: {
        phone: ['Edge 2026', 'Edge 70 Pro+', 'Edge 70 Pro', 'Edge 70', 'Edge 60 Pro', 'Razr 70 Ultra', 'Razr 70+', 'Razr 70', 'Razr Ultra 2026', 'Razr+ 2026', 'Razr 2026', 'Moto G86', 'Moto G56', 'Moto G Power 2026', 'Moto G Play 2026', 'Moto G34', 'Moto E14'],
        tablet: ['Moto Tab G70', 'Moto Tab G62'],
        watch: ['Moto Watch 100', 'Moto Watch 70'],
      },
    },
    {
      name: 'Huawei',
      colors: ['Negro', 'Blanco', 'Azul', 'Gris', 'Dorado', 'Verde', 'Plata'],
      models: {
        phone: ['Pura 90 Ultra', 'Pura 90 Pro Max', 'Pura 90 Pro', 'Pura 90', 'Pura 80 Ultra', 'Pura 80 Pro', 'Pura 80', 'Mate 80 RS Ultimate Design', 'Mate 80 Pro', 'Mate 80', 'Mate 60 Pro', 'Nova 14', 'Nova 13', 'Nova Y72', 'Y9a'],
        tablet: ['MatePad Pro 13.2', 'MatePad 11.5', 'MatePad 11', 'MatePad SE 11'],
        watch: ['Watch GT 6', 'Watch GT 5', 'Watch GT 4', 'Watch Fit 4', 'Watch Fit 3', 'Watch 5'],
      },
    },
    {
      name: 'Honor',
      colors: ['Negro', 'Blanco', 'Azul', 'Verde', 'Gris', 'Plata'],
      models: {
        phone: ['Honor Magic 8 RSR Porsche Design', 'Honor Magic 8 Pro', 'Honor Magic 8', 'Honor Magic 7 Pro', 'Honor 400 Pro', 'Honor 400', 'Honor X9c', 'Honor X7c', 'Honor Magic 6 Lite'],
        tablet: ['Honor Pad 10', 'Honor Pad 9', 'Honor Pad X9'],
      },
    },
    {
      name: 'Oppo',
      colors: ['Negro', 'Azul', 'Verde', 'Dorado', 'Púrpura'],
      models: {
        phone: ['Find X9 Ultra', 'Find X9 Pro', 'Find X9', 'Reno 15 Pro Mini', 'Reno 15 Pro', 'Reno 15', 'Reno 14 Pro', 'Reno 14', 'A5 Pro', 'A5', 'A78'],
        tablet: ['OPPO Pad 4 Pro', 'OPPO Pad 3', 'OPPO Pad Air'],
      },
    },
    {
      name: 'Vivo',
      colors: ['Negro', 'Azul', 'Violeta', 'Dorado'],
      models: {
        phone: ['vivo X300 Ultra', 'vivo X300 Pro', 'vivo X300', 'vivo X300 FE', 'vivo X Fold5', 'vivo V60', 'vivo V60 Lite', 'vivo Y21d', 'vivo Y04s', 'vivo V40'],
        tablet: ['vivo Pad 5', 'vivo Pad 3', 'vivo Pad Air'],
      },
    },
    {
      name: 'Realme',
      colors: ['Negro', 'Azul', 'Amarillo', 'Verde', 'Blanco', 'Púrpura'],
      models: {
        phone: ['Realme GT 8 Pro', 'Realme GT 8', 'Realme GT 7 Pro', 'Realme 15 Pro', 'Realme 15', 'Realme 14 Pro+', 'Realme 14', 'Realme C85', 'Realme C75', 'Realme Note 60', 'Realme Note 50'],
        tablet: ['Realme Pad 2', 'Realme Pad Mini'],
      },
    },
    {
      name: 'Tecno',
      colors: ['Negro', 'Azul', 'Verde', 'Dorado'],
      models: {
        phone: ['Tecno Camon 40 Premier', 'Tecno Camon 40 Pro', 'Tecno Camon 40', 'Tecno Spark 40 Pro', 'Tecno Spark 30', 'Tecno Pova 7', 'Tecno Pova 6', 'Tecno Phantom V Fold2'],
      },
    },
    {
      name: 'Infinix',
      colors: ['Negro', 'Azul', 'Verde', 'Dorado', 'Blanco'],
      models: {
        phone: ['Infinix Note 50 Pro+', 'Infinix Note 50 Pro', 'Infinix Note 50', 'Infinix Hot 60 Pro', 'Infinix Hot 50', 'Infinix Smart 10', 'Infinix Zero 40'],
        tablet: ['Infinix XPad'],
      },
    },
    {
      name: 'Google',
      aliases: ['Pixel'],
      colors: ['Obsidiana', 'Porcelana', 'Verde liquen', 'Rosa', 'Azul', 'Negro', 'Blanco'],
      models: {
        phone: ['Pixel 11 Pro XL', 'Pixel 11 Pro', 'Pixel 11', 'Pixel 10 Pro XL', 'Pixel 10 Pro', 'Pixel 10', 'Pixel 9 Pro XL', 'Pixel 9 Pro', 'Pixel 9', 'Pixel 9a', 'Pixel 8 Pro', 'Pixel 8'],
        tablet: ['Pixel Tablet'],
        watch: ['Pixel Watch 4', 'Pixel Watch 3', 'Pixel Watch 2'],
      },
    },
    {
      name: 'OnePlus',
      colors: ['Negro', 'Verde', 'Azul', 'Blanco'],
      models: {
        phone: ['OnePlus 15', 'OnePlus 13', 'OnePlus 13R', 'OnePlus Nord 5', 'OnePlus Nord CE 5', 'OnePlus 12'],
        tablet: ['OnePlus Pad 3', 'OnePlus Pad 2'],
        watch: ['OnePlus Watch 3', 'OnePlus Watch 2'],
      },
    },
    {
      name: 'Nokia',
      colors: ['Negro', 'Azul', 'Gris'],
      models: {
        phone: ['Nokia G42 5G', 'Nokia G22', 'Nokia C32', 'Nokia C22'],
        tablet: ['Nokia T21', 'Nokia T10'],
      },
    },
    {
      name: 'ZTE',
      colors: ['Negro', 'Azul', 'Gris', 'Plata'],
      models: {
        phone: ['ZTE Blade V70', 'ZTE Blade A73', 'ZTE Blade A54', 'ZTE Blade A34'],
      },
    },
    {
      name: 'Alcatel',
      colors: ['Negro', 'Azul'],
      models: {
        phone: ['Alcatel 1B', 'Alcatel 1S', 'Alcatel 1V'],
      },
    },
    {
      name: 'Itel',
      colors: ['Negro', 'Azul', 'Verde', 'Púrpura'],
      models: {
        phone: ['Itel A80', 'Itel A70', 'Itel A60', 'Itel A18'],
      },
    },
    {
      name: 'TCL',
      colors: ['Negro', 'Azul', 'Gris'],
      models: {
        phone: ['TCL 60 SE', 'TCL 505', 'TCL 503', 'TCL 403'],
      },
    },
    {
      name: 'Asus',
      colors: ['Negro', 'Blanco', 'Verde', 'Azul'],
      models: {
        phone: ['ROG Phone 9 Pro', 'ROG Phone 9', 'Zenfone 12 Ultra', 'ROG Phone 8', 'Zenfone 11 Ultra'],
      },
    },
    {
      name: 'Lenovo',
      colors: ['Gris', 'Azul', 'Blanco'],
      models: {
        tablet: ['Lenovo Tab Plus', 'Lenovo Tab P12', 'Lenovo Tab M11', 'Lenovo Tab M10 Plus', 'Lenovo Yoga Tab 13', 'Lenovo Legion Tab'],
      },
    },
    {
      name: 'Amazfit',
      colors: ['Negro', 'Gris', 'Plata', 'Azul', 'Verde'],
      models: {
        watch: ['Amazfit T-Rex 3', 'Amazfit Active 2', 'Amazfit Bip 6', 'Amazfit GTR 4', 'Amazfit GTS 4'],
      },
    },
  ];

  const DEFAULT_COLORS = ['Negro', 'Blanco', 'Gris', 'Plata', 'Azul', 'Dorado', 'Verde', 'Rosa', 'Púrpura', 'Rojo'];

  function normalize(text) {
    return String(text == null ? '' : text)
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .trim()
      .toLowerCase();
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function kindOfCategory(name) {
    const text = normalize(name);
    if (!text) return null;
    if (text.indexOf('tablet') !== -1 || text.indexOf('ipad') !== -1 || text.indexOf('pad') !== -1 || /\btab\b/.test(text)) {
      return 'tablet';
    }
    if (text.indexOf('reloj') !== -1 || text.indexOf('watch') !== -1) return 'watch';
    if (text.indexOf('portatil') !== -1 || text.indexOf('laptop') !== -1 ||
        text.indexOf('macbook') !== -1 || text.indexOf('notebook') !== -1) {
      return 'laptop';
    }
    if (text.indexOf('telefono') !== -1 || text.indexOf('celular') !== -1 ||
        text.indexOf('smartphone') !== -1 || text.indexOf('phone') !== -1) {
      return 'phone';
    }
    return null;
  }

  /* Dígito de control del IMEI, igual que lo valida el servidor. */
  function luhnCheck(value) {
    return String(value).split('').reverse().reduce(function (sum, digit, index) {
      const number = Number(digit) * (index % 2 ? 2 : 1);
      return sum + (number > 9 ? number - 9 : number);
    }, 0) % 10 === 0;
  }

  function allowsGeneratedSerial(categoryName) {
    const kind = kindOfCategory(categoryName);
    return kind === 'tablet' || kind === 'watch' || kind === 'laptop';
  }

  function isGeneratedSerial(value) {
    return /^(TAB|REL|LAP)-\d{4,9}$/i.test(String(value == null ? '' : value).trim());
  }

  function serialLabel(value) {
    return isGeneratedSerial(value) ? 'Código' : 'IMEI';
  }

  function generatedPrefix(categoryName) {
    const kind = kindOfCategory(categoryName);
    if (kind === 'watch') return 'REL';
    if (kind === 'laptop') return 'LAP';
    return 'TAB';
  }

  function findBrand(name) {
    const key = normalize(name);
    if (!key) return null;
    for (let i = 0; i < BRANDS.length; i += 1) {
      const brand = BRANDS[i];
      if (normalize(brand.name) === key) return brand;
      const aliases = brand.aliases || [];
      for (let j = 0; j < aliases.length; j += 1) {
        if (normalize(aliases[j]) === key) return brand;
      }
    }
    return null;
  }

  /* Marcas y modelos editables desde el sistema (hoy: portátiles). */
  const DYNAMIC = {};

  function setDynamicCatalog(kind, payload) {
    const key = normalize(kind);
    if (!key) return;
    const data = payload || {};
    const brands = [];
    const modelsByKey = {};
    (data.brands || []).forEach(function (row) {
      const name = String((row && (row.brand || row.name)) || '').trim();
      if (name && !modelsByKey.hasOwnProperty(normalize(name))) {
        brands.push(name);
        modelsByKey[normalize(name)] = [];
      }
    });
    (data.models || []).forEach(function (row) {
      const brandName = String((row && row.brand) || '').trim();
      const model = String((row && row.name) || '').trim();
      if (!brandName || !model) return;
      const brandKey = normalize(brandName);
      if (!modelsByKey.hasOwnProperty(brandKey)) {
        brands.push(brandName);
        modelsByKey[brandKey] = [];
      }
      if (modelsByKey[brandKey].indexOf(model) === -1) modelsByKey[brandKey].push(model);
    });
    DYNAMIC[key] = { brands: brands, modelsByKey: modelsByKey };
  }

  function dynamicCatalog(kind) {
    return DYNAMIC[normalize(kind)] || null;
  }

  function isDynamicBrand(kind, brandName) {
    const catalog = dynamicCatalog(kind);
    if (!catalog) return false;
    return catalog.modelsByKey.hasOwnProperty(normalize(brandName));
  }

  function modelsFor(brandName, kind) {
    const catalog = dynamicCatalog(kind);
    if (catalog) {
      const list = catalog.modelsByKey[normalize(brandName)];
      if (list) return list.slice();
    }
    const brand = findBrand(brandName);
    if (!brand) return [];
    if (kind) return (brand.models[kind] || []).slice();
    return (brand.models.phone || [])
      .concat(brand.models.tablet || [])
      .concat(brand.models.watch || []);
  }

  function colorsFor(brandName) {
    const brand = findBrand(brandName);
    return (brand ? brand.colors : DEFAULT_COLORS).slice();
  }

  function brandsFor(kind) {
    const catalog = dynamicCatalog(kind);
    const statics = BRANDS.filter(function (brand) {
      return modelsFor(brand.name, kind).length > 0;
    }).map(function (brand) {
      return brand.name;
    });
    if (!catalog) return statics;
    const merged = catalog.brands.slice();
    statics.forEach(function (name) {
      if (!isDynamicBrand(kind, name) && normalize(name) !== '') merged.push(name);
    });
    return merged;
  }

  function memoryValues(kind) {
    if (kind === 'watch') return ['8', '16', '32', '64'];
    return ['8', '16', '32', '64', '128', '256', '512', '1024'];
  }

  function fillSelect(select, values, options) {
    if (!select) return;
    const opts = options || {};
    const selected = opts.selected || '';
    const parts = ['<option value="">' + escapeHtml(opts.placeholder || 'Selecciona…') + '</option>'];
    values.forEach(function (value) {
      parts.push(
        '<option value="' + escapeHtml(value) + '"' + (value === selected ? ' selected' : '') + '>' +
        escapeHtml(value) + '</option>'
      );
    });
    if (opts.otherLabel) {
      parts.push(
        '<option value="' + OTHER + '"' + (selected === OTHER ? ' selected' : '') + '>' +
        escapeHtml(opts.otherLabel) + '</option>'
      );
    }
    select.innerHTML = parts.join('');
  }

  function read(select, otherInput) {
    if (!select) return '';
    if (select.value === OTHER) {
      return otherInput ? String(otherInput.value || '').trim() : '';
    }
    return String(select.value || '').trim();
  }

  function toggleOther(select, otherInput) {
    if (!select || !otherInput) return;
    const isOther = select.value === OTHER;
    otherInput.hidden = !isOther;
    if (!isOther) otherInput.value = '';
  }

  function selectedCategoryName(select) {
    if (!select) return '';
    const option = select.options[select.selectedIndex];
    return option ? option.textContent : '';
  }

  function syncDependents(fields, kind) {
    const brandName = read(fields.brand, fields.brandOther);
    const brand = findBrand(brandName) || (isDynamicBrand(kind, brandName) ? { name: brandName } : null);
    const previousMemory = fields.memory ? String(fields.memory.value || '') : '';
    const memories = memoryValues(kind);

    fillSelect(fields.model, modelsFor(brandName, kind), {
      placeholder: brandName ? 'Selecciona el modelo' : 'Selecciona la marca primero',
      otherLabel: 'Otro modelo…',
    });
    fillSelect(fields.color, colorsFor(brandName), {
      placeholder: 'Selecciona el color',
      otherLabel: 'Otro color…',
    });
    fillSelect(fields.memory, memories, {
      placeholder: 'Sin especificar',
      selected: memories.indexOf(previousMemory) !== -1 ? previousMemory : '',
    });

    if (fields.model) fields.model.disabled = !brandName;
    if (fields.color) fields.color.disabled = !brandName;

    if (brandName && !brand) {
      if (fields.model) fields.model.value = OTHER;
      if (fields.color) fields.color.value = OTHER;
    }

    toggleOther(fields.model, fields.modelOther);
    toggleOther(fields.color, fields.colorOther);
  }

  function sync(fields, options) {
    const opts = options || {};
    const kind = kindOfCategory(selectedCategoryName(fields.category));
    const previous = opts.keepBrand ? read(fields.brand, fields.brandOther) : '';
    const available = brandsFor(kind);
    const keep = previous && available.indexOf(previous) !== -1 ? previous : '';

    fillSelect(fields.brand, available, {
      placeholder: 'Selecciona la marca',
      otherLabel: 'Otra marca…',
      selected: keep,
    });
    toggleOther(fields.brand, fields.brandOther);
    syncDependents(fields, kind);
  }

  function setSelectOrOther(select, other, rawValue) {
    if (!select) return;
    const value = String(rawValue == null ? '' : rawValue).trim();
    let found = false;
    if (value) {
      for (let i = 0; i < select.options.length; i += 1) {
        if (select.options[i].value === value) {
          select.value = value;
          found = true;
          break;
        }
      }
    }
    if (found) {
      select.value = value;
      if (other) {
        other.value = '';
        other.hidden = true;
      }
      return;
    }
    if (!value) {
      select.value = '';
      if (other) {
        other.value = '';
        other.hidden = true;
      }
      return;
    }
    select.value = OTHER;
    if (other) {
      other.value = value;
      other.hidden = false;
    }
  }

  /* Rellena el formulario con los datos de un equipo ya registrado. */
  function apply(fields, data) {
    if (!fields || !fields.category || !data) return;
    const categoryId = data.category_id == null ? '' : String(data.category_id);
    if (categoryId) {
      for (let i = 0; i < fields.category.options.length; i += 1) {
        if (fields.category.options[i].value === categoryId) {
          fields.category.value = categoryId;
          break;
        }
      }
    }
    sync(fields, { keepBrand: false });

    const brandName = String(data.brand == null ? '' : data.brand).trim();
    const kind = kindOfCategory(selectedCategoryName(fields.category));
    const brand = findBrand(brandName) || (isDynamicBrand(kind, brandName) ? { name: brandName } : null);
    if (brand) {
      if (fields.brand) fields.brand.value = brand.name;
      if (fields.brandOther) {
        fields.brandOther.value = '';
        fields.brandOther.hidden = true;
      }
    } else if (brandName) {
      if (fields.brand) fields.brand.value = OTHER;
      if (fields.brandOther) {
        fields.brandOther.value = brandName;
        fields.brandOther.hidden = false;
      }
    }
    syncDependents(fields, kindOfCategory(selectedCategoryName(fields.category)));
    setSelectOrOther(fields.model, fields.modelOther, data.model);
    setSelectOrOther(fields.color, fields.colorOther, data.color);
    if (fields.memory) {
      const memory = data.memory_gb == null ? '' : String(data.memory_gb);
      let hasMemory = false;
      for (let i = 0; i < fields.memory.options.length; i += 1) {
        if (fields.memory.options[i].value === memory) {
          hasMemory = true;
          break;
        }
      }
      fields.memory.value = hasMemory ? memory : '';
    }
  }

  function bindForm(fields) {
    if (!fields || !fields.category) return;
    fields.category.addEventListener('change', function () {
      sync(fields, { keepBrand: true });
    });
    if (fields.brand) {
      fields.brand.addEventListener('change', function () {
        toggleOther(fields.brand, fields.brandOther);
        syncDependents(fields, kindOfCategory(selectedCategoryName(fields.category)));
      });
    }
    if (fields.brandOther) {
      fields.brandOther.addEventListener('input', function () {
        if (!fields.brand || fields.brand.value !== OTHER) return;
        syncDependents(fields, kindOfCategory(selectedCategoryName(fields.category)));
      });
    }
    if (fields.model) {
      fields.model.addEventListener('change', function () {
        toggleOther(fields.model, fields.modelOther);
      });
    }
    if (fields.color) {
      fields.color.addEventListener('change', function () {
        toggleOther(fields.color, fields.colorOther);
      });
    }
    sync(fields, { keepBrand: false });
  }

  window.DeviceCatalog = {
    OTHER: OTHER,
    kindOfCategory: kindOfCategory,
    allowsGeneratedSerial: allowsGeneratedSerial,
    luhnCheck: luhnCheck,
    isGeneratedSerial: isGeneratedSerial,
    serialLabel: serialLabel,
    generatedPrefix: generatedPrefix,
    findBrand: findBrand,
    brandsFor: brandsFor,
    modelsFor: modelsFor,
    colorsFor: colorsFor,
    fillSelect: fillSelect,
    read: read,
    toggleOther: toggleOther,
    apply: apply,
    bindForm: bindForm,
    setDynamicCatalog: setDynamicCatalog,
    hasDynamicCatalog: function (kind) {
      return dynamicCatalog(kind) !== null;
    },
  };
})(window);
