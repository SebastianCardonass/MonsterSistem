/*
 * Code128-B mínimo y autónomo (sin dependencias externas).
 * Genera SVG a partir de un texto ASCII imprimible.
 */
(function (window) {
  'use strict';

  const PATTERNS = [
    '212222', '222122', '222221', '121223', '121322', '131222', '122213',
    '122312', '132212', '221213', '221312', '231212', '112232', '122132',
    '122231', '113222', '123122', '123221', '223211', '221132', '221231',
    '213212', '223112', '312131', '311222', '321122', '321221', '312212',
    '322112', '322211', '212123', '212321', '232121', '111323', '131123',
    '131321', '112313', '132113', '132311', '211313', '231113', '231311',
    '112133', '112331', '132131', '113123', '113321', '133121', '313121',
    '211331', '231131', '213113', '213311', '213131', '311123', '311321',
    '331121', '312113', '312311', '332111', '314111', '221411', '431111',
    '111224', '111422', '121124', '121421', '141122', '141221', '112214',
    '112412', '122114', '122411', '142112', '142211', '241211', '221114',
    '413111', '241112', '134111', '111242', '121142', '121241', '114212',
    '124112', '124211', '411212', '421112', '421211', '212141', '214121',
    '412121', '111143', '111341', '131141', '114113', '114311', '411113',
    '411311', '113141', '114131', '311141', '411131', '211412', '211214',
    '211232', '2331112',
  ];

  const START_B = 104;
  const START_C = 105;
  const CODE_B = 100;
  const STOP = 106;

  /* Los IMEI y los códigos de producto son solo dígitos. En el subconjunto C
     cada símbolo lleva dos dígitos, así que la etiqueta necesita ~30 % menos
     módulos y las barras quedan más anchas dentro del mismo ancho: eso es lo
     que hace que el lector las lea de forma confiable. */
  function buildValues(text) {
    if (/^\d{4,}$/.test(text)) {
      const values = [START_C];
      let index = 0;
      while (index + 1 < text.length) {
        values.push(Number(text.slice(index, index + 2)));
        index += 2;
      }
      if (index < text.length) {
        values.push(CODE_B);
        values.push(text.charCodeAt(index) - 32);
      }
      return values;
    }
    const values = [START_B];
    for (let index = 0; index < text.length; index += 1) {
      const code = text.charCodeAt(index);
      if (code < 32 || code > 126) {
        throw new Error('El código contiene caracteres no compatibles con Code128-B.');
      }
      values.push(code - 32);
    }
    return values;
  }

  function buildBits(text) {
    const body = String(text || '');
    const values = buildValues(body);
    let checksum = values[0];
    for (let index = 1; index < values.length; index += 1) {
      checksum += values[index] * index;
    }
    values.push(checksum % 103);
    values.push(STOP);

    const bits = [];
    values.forEach(function (value) {
      const pattern = PATTERNS[value];
      let bar = true;
      for (let i = 0; i < pattern.length; i += 1) {
        const width = Number(pattern.charAt(i));
        for (let unit = 0; unit < width; unit += 1) {
          bits.push(bar ? 1 : 0);
        }
        bar = !bar;
      }
    });
    return bits;
  }

  function renderSvg(text, options) {
    const opts = options || {};
    const moduleWidth = Number(opts.moduleWidth) || 1.5;
    const height = Number(opts.height) || 42;
    const quiet = Number(opts.quietZone) || 10;
    const bits = buildBits(String(text || ''));
    const totalUnits = bits.length + quiet * 2;
    const width = totalUnits * moduleWidth;

    const style = opts.fill
      ? 'width:100%;height:100%;display:block'
      : 'width:100%;height:' + height + 'px;display:block';

    const parts = [];
    let index = 0;
    while (index < bits.length) {
      if (bits[index] !== 1) {
        index += 1;
        continue;
      }
      let run = 1;
      while (index + run < bits.length && bits[index + run] === 1) run += 1;
      const x = (quiet + index) * moduleWidth;
      parts.push(
        '<rect x="' + x.toFixed(2) + '" y="0" width="' + (run * moduleWidth).toFixed(2) +
        '" height="' + height + '" fill="#000"/>'
      );
      index += run;
    }

    return (
      '<svg xmlns="http://www.w3.org/2000/svg" width="' + width.toFixed(2) +
      '" height="' + height + '" viewBox="0 0 ' + width.toFixed(2) + ' ' + height +
      '" role="img" aria-label="Código de barras ' + escapeAttr(text) + '" ' +
      'preserveAspectRatio="none" shape-rendering="crispEdges" style="' + style + '">' +
      '<rect width="100%" height="100%" fill="#fff"/>' + parts.join('') + '</svg>'
    );
  }

  function escapeAttr(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function isValid(text) {
    try {
      buildBits(String(text || ''));
      return true;
    } catch (error) {
      return false;
    }
  }

  window.Code128 = {
    renderSvg: renderSvg,
    isValid: isValid,
  };
})(window);
