(() => {
  const bar = document.querySelector('[data-debug-bar]');
  if (!bar) return;
  const cookie = bar.dataset.cookie;
  const current = bar.dataset.current;

  const reload = () => {
    const url = new URL(location.href);
    url.searchParams.delete('now');
    url.searchParams.delete('standalone');
    location.replace(url);
  };
  const setNow = (value) => {
    document.cookie = value
      ? `${cookie}=${value}; path=/; SameSite=Lax`
      : `${cookie}=; path=/; max-age=0; SameSite=Lax`;
    reload();
  };

  bar.open = localStorage.getItem('debug-bar-open') === '1';
  bar.addEventListener('toggle', () =>
    localStorage.setItem('debug-bar-open', bar.open ? '1' : '0'),
  );

  bar.querySelectorAll('[data-debug-now]').forEach((btn) => {
    btn.setAttribute('aria-pressed', String(btn.dataset.debugNow === current));
    btn.addEventListener('click', () => setNow(btn.dataset.debugNow));
  });
  bar.querySelector('[data-debug-form]').addEventListener('submit', (event) => {
    event.preventDefault();
    setNow(event.target.elements.now.value);
  });

  const app = bar.querySelector('[data-debug-standalone]');
  app.checked = 'previewStandalone' in document.documentElement.dataset;
  bar.querySelector('[data-debug-app]').hidden = !app.checked;
  app.addEventListener('change', () => {
    sessionStorage.setItem('preview-standalone', app.checked ? '1' : '0');
    reload();
  });
})();
