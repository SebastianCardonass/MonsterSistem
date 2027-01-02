/**
 * MONSTER POS - Camera Barcode Scanner
 * 
 * Escáner universal de códigos de barras e IMEI usando la cámara del celular.
 * Soporta:
 *  - Motor nativo acelerado por hardware: BarcodeDetector API (Android Chrome, Edge, etc.)
 *  - Motor fallback universal autónomo: ZXing (iOS Safari, Firefox, offline)
 *  - Control de linterna (flash/torch)
 *  - Cambio de cámara (trasera / frontal / gran angular)
 *  - Pitido de confirmación con Web Audio API (sin archivos de audio externos)
 *  - Vibración háptica en dispositivos móviles
 *  - Animación de retícula y láser de escaneo de alta visibilidad
 */
(function (window, document) {
  'use strict';

  var isScanning = false;
  var stream = null;
  var videoTrack = null;
  var activeCallback = null;
  var activeOptions = null;
  var videoDevices = [];
  var currentDeviceIndex = 0;
  var torchEnabled = false;
  var animFrameId = null;
  var nativeDetector = null;
  var zxingReader = null;
  var modalEl = null;

  // Formatos estándar admitidos
  var BARCODE_FORMATS = [
    'code_128',
    'code_39',
    'code_93',
    'ean_13',
    'ean_8',
    'upc_a',
    'upc_e',
    'itf',
    'qr_code',
    'data_matrix'
  ];

  // ---------------------------------------------------------------------------
  // Sonido y vibración
  // ---------------------------------------------------------------------------
  function playBeep() {
    try {
      var AudioContextClass = window.AudioContext || window.webkitAudioContext;
      if (!AudioContextClass) return;
      var ctx = new AudioContextClass();
      var osc = ctx.createOscillator();
      var gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(1850, ctx.currentTime);
      gain.gain.setValueAtTime(0.2, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.1);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.1);
    } catch (e) {
      // AudioContext bloqueado o no soportado
    }
  }

  function doVibrate() {
    if (navigator.vibrate) {
      try {
        navigator.vibrate([80]);
      } catch (e) {}
    }
  }

  // ---------------------------------------------------------------------------
  // Construcción del Modal de Escaneo en DOM
  // ---------------------------------------------------------------------------
  function buildModal() {
    if (modalEl) return modalEl;

    var overlay = document.createElement('div');
    overlay.className = 'cam-scanner-overlay';
    overlay.id = 'cam-scanner-overlay';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.setAttribute('aria-label', 'Escáner de código de barras con cámara');
    overlay.hidden = true;

    overlay.innerHTML = [
      '<div class="cam-scanner-modal">',
      '  <header class="cam-scanner-header">',
      '    <div class="cam-scanner-title-box">',
      '      <span class="cam-scanner-badge">',
      '        <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg>',
      '        EN VIVO',
      '      </span>',
      '      <h2 class="cam-scanner-title" id="cam-scanner-title">Escanear código</h2>',
      '    </div>',
      '    <div class="cam-scanner-actions">',
      '      <button type="button" class="cam-scanner-icon-btn" id="cam-btn-torch" title="Activar/desactivar linterna" aria-label="Linterna" hidden>',
      '        <svg viewBox="0 0 24 24"><path d="M18 6l-3.5 7h4L10 22l2.5-9h-4L12 2z"/></svg>',
      '      </button>',
      '      <button type="button" class="cam-scanner-icon-btn" id="cam-btn-switch" title="Cambiar de cámara" aria-label="Cambiar de cámara" hidden>',
      '        <svg viewBox="0 0 24 24"><path d="M20 7h-3l-2-2H9L7 7H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2z"/><path d="M12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"/></svg>',
      '      </button>',
      '      <button type="button" class="cam-scanner-icon-btn cam-scanner-btn-close" id="cam-btn-close" title="Cerrar escáner" aria-label="Cerrar">',
      '        <svg viewBox="0 0 24 24"><path d="M18 6L6 18M6 6l12 12"/></svg>',
      '      </button>',
      '    </div>',
      '  </header>',
      '  <div class="cam-scanner-viewport" id="cam-scanner-viewport">',
      '    <video id="cam-scanner-video" playsinline autoplay muted></video>',
      '    <div class="cam-scanner-reticle" id="cam-scanner-reticle">',
      '      <div class="cam-corner top-left"></div>',
      '      <div class="cam-corner top-right"></div>',
      '      <div class="cam-corner bottom-left"></div>',
      '      <div class="cam-corner bottom-right"></div>',
      '      <div class="cam-scanner-laser"></div>',
      '    </div>',
      '    <div class="cam-scanner-detected-pill" id="cam-detected-pill" hidden>',
      '      <svg viewBox="0 0 24 24" width="16" height="16"><path d="M20 6L9 17l-5-5"/></svg>',
      '      <span id="cam-detected-text">¡Detectado!</span>',
      '    </div>',
      '  </div>',
      '  <footer class="cam-scanner-footer">',
      '    <p class="cam-scanner-tip" id="cam-scanner-tip">Apunta la cámara al código de barras o IMEI del equipo.</p>',
      '    <button type="button" class="btn btn-ghost cam-scanner-btn-cancel" id="cam-btn-cancel">Cerrar / Ingresar manualmente</button>',
      '  </footer>',
      '</div>'
    ].join('');

    document.body.appendChild(overlay);
    modalEl = overlay;

    // Listeners básicos
    document.getElementById('cam-btn-close').addEventListener('click', close);
    document.getElementById('cam-btn-cancel').addEventListener('click', close);
    document.getElementById('cam-btn-torch').addEventListener('click', toggleTorch);
    document.getElementById('cam-btn-switch').addEventListener('click', switchCamera);

    overlay.addEventListener('click', function (e) {
      if (e.target === overlay) close();
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && isScanning) {
        close();
      }
    });

    return modalEl;
  }

  // ---------------------------------------------------------------------------
  // Linterna (Flash/Torch)
  // ---------------------------------------------------------------------------
  function syncTorchSupport() {
    var torchBtn = document.getElementById('cam-btn-torch');
    if (!torchBtn) return;
    if (!videoTrack || typeof videoTrack.getCapabilities !== 'function') {
      torchBtn.hidden = true;
      return;
    }
    try {
      var capabilities = videoTrack.getCapabilities() || {};
      if (capabilities.torch) {
        torchBtn.hidden = false;
        torchBtn.classList.toggle('is-active', torchEnabled);
      } else {
        torchBtn.hidden = true;
      }
    } catch (e) {
      torchBtn.hidden = true;
    }
  }

  function toggleTorch() {
    if (!videoTrack) return;
    try {
      torchEnabled = !torchEnabled;
      videoTrack.applyConstraints({
        advanced: [{ torch: torchEnabled }]
      }).then(function () {
        var torchBtn = document.getElementById('cam-btn-torch');
        if (torchBtn) torchBtn.classList.toggle('is-active', torchEnabled);
      }).catch(function () {
        torchEnabled = !torchEnabled;
      });
    } catch (e) {}
  }

  // ---------------------------------------------------------------------------
  // Dispositivos de cámara (Frontal / Trasera / Múltiples)
  // ---------------------------------------------------------------------------
  function syncCamerasList() {
    var switchBtn = document.getElementById('cam-btn-switch');
    if (!switchBtn || !navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;

    navigator.mediaDevices.enumerateDevices().then(function (devices) {
      videoDevices = devices.filter(function (d) { return d.kind === 'videoinput'; });
      if (switchBtn) {
        switchBtn.hidden = videoDevices.length <= 1;
      }
    }).catch(function () {
      if (switchBtn) switchBtn.hidden = true;
    });
  }

  function switchCamera() {
    if (videoDevices.length <= 1) return;
    currentDeviceIndex = (currentDeviceIndex + 1) % videoDevices.length;
    restartStream();
  }

  // ---------------------------------------------------------------------------
  // Inicialización de la Cámara Web / Celular
  // ---------------------------------------------------------------------------
  function startStream() {
    var videoEl = document.getElementById('cam-scanner-video');
    if (!videoEl) return Promise.reject(new Error('Elemento de video no encontrado.'));

    var constraints = {
      video: {
        width: { ideal: 1280 },
        height: { ideal: 720 }
      },
      audio: false
    };

    if (videoDevices.length > 0 && videoDevices[currentDeviceIndex] && videoDevices[currentDeviceIndex].deviceId) {
      constraints.video.deviceId = { exact: videoDevices[currentDeviceIndex].deviceId };
    } else {
      constraints.video.facingMode = { ideal: 'environment' }; // Cámara trasera por defecto
    }

    return navigator.mediaDevices.getUserMedia(constraints).then(function (mediaStream) {
      stream = mediaStream;
      videoTrack = mediaStream.getVideoTracks()[0] || null;
      videoEl.srcObject = mediaStream;
      return new Promise(function (resolve) {
        videoEl.onloadedmetadata = function () {
          videoEl.play().then(resolve).catch(resolve);
        };
      });
    });
  }

  function stopStream() {
    if (animFrameId) {
      cancelAnimationFrame(animFrameId);
      animFrameId = null;
    }
    if (zxingReader) {
      try {
        zxingReader.reset();
      } catch (e) {}
      zxingReader = null;
    }
    if (stream) {
      try {
        stream.getTracks().forEach(function (track) {
          track.stop();
        });
      } catch (e) {}
      stream = null;
      videoTrack = null;
    }
    torchEnabled = false;
  }

  function restartStream() {
    stopStream();
    startStream().then(function () {
      syncTorchSupport();
      startDecodingLoop();
    }).catch(function (err) {
      if (window.App && App.showError) App.showError(err);
    });
  }

  // ---------------------------------------------------------------------------
  // Ciclos de Escaneo: BarcodeDetector nativo o ZXing fallback
  // ---------------------------------------------------------------------------
  function loadZXing() {
    if (window.ZXing && window.ZXing.BrowserMultiFormatReader) {
      return Promise.resolve(window.ZXing);
    }
    return new Promise(function (resolve, reject) {
      var script = document.createElement('script');
      script.src = '/js/zxing.min.js?v=20261105e';
      script.onload = function () {
        if (window.ZXing) resolve(window.ZXing);
        else reject(new Error('No se pudo cargar la librería ZXing.'));
      };
      script.onerror = function () {
        reject(new Error('Error de red al cargar el decodificador de código de barras.'));
      };
      document.head.appendChild(script);
    });
  }

  function startDecodingLoop() {
    if (!isScanning) return;

    var videoEl = document.getElementById('cam-scanner-video');
    if (!videoEl) return;

    // Intento 1: BarcodeDetector API nativo
    if ('BarcodeDetector' in window) {
      try {
        if (!nativeDetector) {
          nativeDetector = new window.BarcodeDetector({ formats: BARCODE_FORMATS });
        }
        var lastCheck = 0;
        function nativeLoop(timestamp) {
          if (!isScanning) return;
          if (timestamp - lastCheck >= 90) { // ~11 lecturas por segundo
            lastCheck = timestamp;
            if (videoEl.readyState >= 2) {
              nativeDetector.detect(videoEl).then(function (barcodes) {
                if (barcodes && barcodes.length > 0 && isScanning) {
                  var raw = barcodes[0].rawValue;
                  if (raw && raw.trim()) {
                    handleCodeFound(raw.trim());
                    return;
                  }
                }
                if (isScanning) animFrameId = requestAnimationFrame(nativeLoop);
              }).catch(function () {
                if (isScanning) animFrameId = requestAnimationFrame(nativeLoop);
              });
              return;
            }
          }
          if (isScanning) animFrameId = requestAnimationFrame(nativeLoop);
        }
        animFrameId = requestAnimationFrame(nativeLoop);
        return;
      } catch (e) {
        // Fallback a ZXing si falla el detector nativo
      }
    }

    // Intento 2: ZXing autónomo
    loadZXing().then(function (ZXing) {
      if (!isScanning) return;
      zxingReader = new ZXing.BrowserMultiFormatReader();
      var deviceId = (videoDevices[currentDeviceIndex] && videoDevices[currentDeviceIndex].deviceId) || undefined;
      zxingReader.decodeFromVideoDevice(deviceId, videoEl, function (result, err) {
        if (result && isScanning) {
          var text = result.getText();
          if (text && text.trim()) {
            handleCodeFound(text.trim());
          }
        }
      });
    }).catch(function (err) {
      console.warn('ZXing fallback failed:', err);
    });
  }

  // ---------------------------------------------------------------------------
  // Manejo de Código Detectado
  // ---------------------------------------------------------------------------
  function handleCodeFound(code) {
    if (!isScanning) return;
    isScanning = false; // Detener lecturas duplicadas

    playBeep();
    doVibrate();

    var reticle = document.getElementById('cam-scanner-reticle');
    var pill = document.getElementById('cam-detected-pill');
    var textEl = document.getElementById('cam-detected-text');

    if (reticle) reticle.classList.add('is-success');
    if (pill && textEl) {
      textEl.textContent = code;
      pill.hidden = false;
    }

    // Pequeña pausa de 260ms para retroalimentación visual al usuario
    setTimeout(function () {
      var callback = activeCallback;
      var options = activeOptions || {};
      close();

      if (options.targetInput) {
        var inputNode = typeof options.targetInput === 'string'
          ? document.querySelector(options.targetInput)
          : options.targetInput;
        if (inputNode) {
          inputNode.value = code;
          inputNode.dispatchEvent(new Event('input', { bubbles: true }));
          inputNode.dispatchEvent(new Event('change', { bubbles: true }));
        }
      }

      if (typeof callback === 'function') {
        callback(code);
      }
    }, 260);
  }

  // ---------------------------------------------------------------------------
  // API Pública
  // ---------------------------------------------------------------------------
  function open(callback, options) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      var msg = 'Tu navegador o conexión actual no permite el uso de la cámara. Verifica que la página esté usando HTTPS o localhost.';
      if (window.App && App.toast) App.toast(msg, 'warning');
      else alert(msg);
      return Promise.reject(new Error(msg));
    }

    buildModal();
    activeCallback = callback;
    activeOptions = options || {};

    var titleEl = document.getElementById('cam-scanner-title');
    var tipEl = document.getElementById('cam-scanner-tip');
    var reticle = document.getElementById('cam-scanner-reticle');
    var pill = document.getElementById('cam-detected-pill');

    if (titleEl) titleEl.textContent = activeOptions.title || 'Escanear código de barras o IMEI';
    if (tipEl) tipEl.textContent = activeOptions.tip || 'Apunta la cámara al código de barras o IMEI del equipo.';
    if (reticle) reticle.classList.remove('is-success');
    if (pill) pill.hidden = true;

    modalEl.hidden = false;
    document.body.classList.add('cam-scanner-open');
    isScanning = true;

    syncCamerasList();

    return startStream().then(function () {
      syncTorchSupport();
      startDecodingLoop();
    }).catch(function (error) {
      close();
      var errText = 'No se pudo acceder a la cámara. Por favor autoriza los permisos de cámara en tu celular o navegador.';
      if (window.App && App.hasOpenForm && App.hasOpenForm()) {
        App.toast(errText, 'warning');
      } else if (window.App && App.fire) {
        App.fire({
          icon: 'warning',
          title: 'Permiso de cámara requerido',
          text: errText
        });
      } else {
        alert(errText);
      }
      throw error;
    });
  }

  function close() {
    isScanning = false;
    activeCallback = null;
    activeOptions = null;
    stopStream();

    if (modalEl) {
      modalEl.hidden = true;
    }
    document.body.classList.remove('cam-scanner-open');
  }

  window.CameraScanner = {
    open: open,
    close: close,
    isScanning: function () { return isScanning; },
    playBeep: playBeep,
    vibrate: doVibrate
  };

  // Exponer en App si ya está cargado
  if (window.App) {
    window.App.openCameraScanner = open;
  }

})(window, document);
