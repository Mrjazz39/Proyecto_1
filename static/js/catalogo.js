document.addEventListener('submit', async (event) => {
  const form = event.target.closest('.form-guardar-api');
  if (!form) return;
  event.preventDefault();
  const button = form.querySelector('button[type="submit"]');
  const status = form.querySelector('.estado-guardado');
  const original = button.textContent;
  button.disabled = true;
  button.classList.add('guardando');
  if (status) status.textContent = '';
  try {
    const response = await fetch(form.action, { method: 'POST', body: new FormData(form), headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' } });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.mensaje || 'No se pudo guardar.');
    if (button.classList.contains('inicio-guardar')) {
      button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7"/></svg>';
      button.classList.remove('guardando');
      button.classList.add('inicio-guardado');
      button.setAttribute('aria-label', data.mensaje);
      button.title = data.mensaje;
    } else {
      button.textContent = data.ya_guardada ? '✓ Ya estaba guardada' : '✓ Guardada';
      button.classList.remove('guardando');
      button.classList.add('boton-guardado');
      button.setAttribute('aria-label', data.mensaje);
    }
    form.replaceWith(button);
  } catch (error) {
    button.disabled = false;
    button.classList.remove('guardando');
    button.textContent = original;
    if (status) status.textContent = error.message || 'No se pudo guardar. Intenta de nuevo.';
  }
});