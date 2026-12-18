(() => {
  const root = document.documentElement;
  root.classList.add('has-js');

  let stored = null;
  try {
    stored = localStorage.getItem('theme');
  } catch (e) {}
  const theme = stored || (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  root.setAttribute('data-theme', theme);

  let standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;

  if ('previewTools' in root.dataset) {
    try {
      const flag = new URLSearchParams(location.search).get('standalone');
      if (flag !== null) sessionStorage.setItem('preview-standalone', flag);
      if (sessionStorage.getItem('preview-standalone') === '1') {
        standalone = true;
        root.dataset.previewStandalone = '';
      }
    } catch (e) {}
  }
  if (standalone && root.dataset.phase === 'during') root.classList.add('is-companion');
})();
