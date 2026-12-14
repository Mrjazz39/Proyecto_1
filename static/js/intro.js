document.addEventListener('DOMContentLoaded', () => {
  const root = document.documentElement;
  const intro = document.getElementById('intro-chefsito');
  if (!intro || !root.classList.contains('intro-chefsito-pendiente')) return;

  try {
    localStorage.setItem('chefsito-intro-v1', root.dataset.introRunId);
  } catch (error) {}

  document.body.classList.add('intro-activa');
  const botonOmitir = document.getElementById('omitir-intro-chefsito');
  let finalizada = false;
  const reduccionMovimiento = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const cerrarIntro = () => {
    if (finalizada) return;
    finalizada = true;
    intro.classList.add('intro-chefsito-salida');
    window.setTimeout(() => {
      root.classList.remove('intro-chefsito-pendiente');
      document.body.classList.remove('intro-activa');
      intro.remove();
    }, reduccionMovimiento ? 40 : 500);
  };

  botonOmitir?.addEventListener('click', cerrarIntro);
  window.setTimeout(cerrarIntro, reduccionMovimiento ? 900 : 2600);
});