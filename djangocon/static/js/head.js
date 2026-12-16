// Runs in <head>, before first paint (base.html loads it without defer), so
// neither the theme nor the companion layout flashes in after the page shows.
// A file rather than an inline script so the Content-Security-Policy can be
// script-src 'self' with no 'unsafe-inline'. Kept small and dependency-free.
(() => {
  const root = document.documentElement;

  // Theme: a toggle choice is remembered; otherwise follow the OS. project.js
  // only handles the toggle click from here on.
  let stored = null;
  try {
    stored = localStorage.getItem('theme');
  } catch (e) {}
  const theme = stored || (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  root.setAttribute('data-theme', theme);

  // Companion mode (_companion.scss): the installed app during conference week.
  let standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  // DEBUG only (data-preview-tools): ?standalone=1 or the debug bar makes this
  // tab behave as the installed app.
  if ('previewTools' in root.dataset) {
    try {
      const flag = new URLSearchParams(location.search).get('standalone');
      if (flag !== null) sessionStorage.setItem('preview-standalone', flag);
      if (sessionStorage.getItem('preview-standalone') === '1') {
        standalone = true;
        root.dataset.previewStandalone = ''; // project.js treats the tab as installed
      }
    } catch (e) {}
  }
  if (standalone && root.dataset.phase === 'during') root.classList.add('is-companion');
})();
