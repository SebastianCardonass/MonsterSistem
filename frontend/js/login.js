/* Login de MONSTER */
(function (window, document) {
  'use strict';

  const form = document.getElementById('login-form');
  const emailInput = document.getElementById('login-email');
  const passwordInput = document.getElementById('login-password');
  const errorBox = document.getElementById('login-error');
  const submitButton = document.getElementById('btn-login');
  const toggleButton = document.getElementById('btn-toggle-password');

  function showError(message) {
    if (!errorBox) return;
    errorBox.textContent = message;
    errorBox.hidden = false;
  }

  function clearError() {
    if (!errorBox) return;
    errorBox.textContent = '';
    errorBox.hidden = true;
  }

  function setLoading(loading) {
    if (!submitButton) return;
    submitButton.disabled = loading;
    submitButton.textContent = loading ? 'Ingresando…' : 'Entrar al sistema';
  }

  async function redirectIfLoggedIn() {
    try {
      const session = await window.App.api('/api/auth/me');
      if (session && session.user) {
        window.App.setCsrf(session.csrf_token);
        window.location.replace('/home');
      }
    } catch (error) {
      /* 401 = no hay sesión: se queda en login */
      if (error && error.status && error.status !== 401) {
        showError(error.message || 'No se pudo verificar la sesión.');
      }
    }
  }

  if (form) {
    form.addEventListener('submit', async function (event) {
      event.preventDefault();
      clearError();

      const email = (emailInput.value || '').trim();
      const password = passwordInput.value || '';

      if (!email) {
        showError('Escribe tu correo electrónico.');
        emailInput.focus();
        return;
      }
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        showError('El correo electrónico no es válido.');
        emailInput.focus();
        return;
      }
      if (!password) {
        showError('Escribe tu contraseña.');
        passwordInput.focus();
        return;
      }

      setLoading(true);
      try {
        const session = await window.App.api('/api/auth/login', {
          method: 'POST',
          body: { email: email, password: password },
        });
        window.App.setCsrf(session.csrf_token);
        const firstName = (session.user.full_name || '').split(/\s+/)[0] || '';
        if (window.Swal) {
          window.Swal.fire({
            icon: 'success',
            title: 'Bienvenido' + (firstName ? ', ' + firstName : ''),
            text: 'Sesión iniciada en ' + (session.user.store_name || 'MONSTER') + '.',
            timer: 1100,
            showConfirmButton: false,
            allowOutsideClick: false,
          });
        }
        window.setTimeout(function () {
          window.location.replace('/home');
        }, 650);
      } catch (error) {
        showError(error.message || 'No se pudo iniciar sesión.');
        passwordInput.value = '';
        passwordInput.focus();
      } finally {
        setLoading(false);
      }
    });
  }

  if (toggleButton && passwordInput) {
    toggleButton.addEventListener('click', function () {
      const visible = passwordInput.type === 'text';
      passwordInput.type = visible ? 'password' : 'text';
      toggleButton.textContent = visible ? 'Ver' : 'Ocultar';
      toggleButton.setAttribute('aria-label', visible ? 'Mostrar contraseña' : 'Ocultar contraseña');
      passwordInput.focus();
    });
  }

  document.addEventListener('DOMContentLoaded', redirectIfLoggedIn);
})(window, document);
