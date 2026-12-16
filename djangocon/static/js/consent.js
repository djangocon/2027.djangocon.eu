(() => {
  const config = document.currentScript.dataset;
  const KEY = 'cookie-consent';
  const MEASUREMENT_ID = config.measurementId || '';
  const PRETIX_HOST = config.pretixHost || '';

  const read = () => {
    try {
      return localStorage.getItem(KEY);
    } catch (e) {
      return null;
    }
  };

  const write = (value) => {
    try {
      localStorage.setItem(KEY, value);
    } catch (e) {}
  };

  const load = () => {
    if (!MEASUREMENT_ID || window.__ga4Loaded) return;
    window.__ga4Loaded = true;

    window.dataLayer = window.dataLayer || [];
    window.gtag = function gtag() {
      window.dataLayer.push(arguments);
    };
    window.gtag('js', new Date());
    window.gtag('config', MEASUREMENT_ID, {
      anonymize_ip: true
    });

    const s = document.createElement('script');
    s.async = true;
    s.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(MEASUREMENT_ID)}`;
    document.head.appendChild(s);
  };

  const isTicketLink = (link) => {
    if (!PRETIX_HOST || !link) return false;
    try {
      return new URL(link.href, window.location.href).host === PRETIX_HOST;
    } catch (e) {
      return false;
    }
  };

  document.addEventListener('click', (event) => {
    if (!window.gtag) return;
    const target = event.target;
    const link = target && target.closest ? target.closest('a') : null;
    if (!isTicketLink(link)) return;

    window.gtag('event', 'select_ticket_link', {
      link_url: link.href,
      link_text: (link.textContent || '').trim().slice(0, 100),
      source_page: window.location.pathname,
      transport_type: 'beacon'
    });
  });

  const stored = read();
  if (stored === 'accepted') load();

  document.addEventListener('DOMContentLoaded', () => {
    const banner = document.getElementById('cookie-banner');
    if (!banner) return;
    if (stored !== 'accepted' && stored !== 'declined') banner.hidden = false;

    const decide = (value) => {
      write(value);
      if (value === 'accepted') load();
      banner.hidden = true;
    };
    const accept = document.getElementById('cookie-accept');
    const decline = document.getElementById('cookie-decline');
    if (accept) accept.addEventListener('click', () => decide('accepted'));
    if (decline) decline.addEventListener('click', () => decide('declined'));
  });
})();
