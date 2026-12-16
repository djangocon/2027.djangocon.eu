// theme toggle (light/dark). Initial value is set synchronously in
// base.html's <head> to avoid a flash; this just handles the click.
document.addEventListener('DOMContentLoaded', () => {
  const toggles = document.querySelectorAll('.theme-toggle');
  if (!toggles.length) return;

  const sync = () => {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    toggles.forEach((btn) => {
      btn.setAttribute('aria-pressed', String(isDark));
    });
  };

  toggles.forEach((btn) => {
    btn.addEventListener('click', () => {
      const next =
        document.documentElement.getAttribute('data-theme') === 'dark'
          ? 'light'
          : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      // Storage can be blocked (private mode, site data off); the toggle must
      // still work for this page, the choice just won't be remembered.
      try {
        localStorage.setItem('theme', next);
      } catch (e) {}
      sync();
    });
  });

  sync();
});

// Hero parallax fallback. The motion itself is defined in _homepage.scss as
// scroll-driven animations; browsers without `animation-timeline: scroll()`
// (Firefox at the time of writing) get the same curves here through the
// --hero-p custom property, which the stylesheet reads via calc().
document.addEventListener('DOMContentLoaded', () => {
  const hero = document.querySelector('.hero-section');
  if (!hero) return;
  if (
    window.CSS &&
    CSS.supports &&
    CSS.supports('animation-timeline', 'scroll()')
  )
    return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

  const RANGE = 0.7; // must match animation-range (70vh) in _homepage.scss
  let ticking = false;

  const update = () => {
    ticking = false;
    const range = window.innerHeight * RANGE || 1;
    const p = Math.min(1, Math.max(0, window.scrollY / range));
    hero.style.setProperty('--hero-p', p.toFixed(4));
  };

  const onScroll = () => {
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(update);
    }
  };

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);
  update();
});

// Section reveal on scroll. The .js-reveal class is added here rather than in
// the template so that with JS off (or before this runs) nothing is ever left
// hidden — the hidden state only exists once we can guarantee we can undo it.
document.addEventListener('DOMContentLoaded', () => {
  const sections = document.querySelectorAll('.content-container');
  if (!sections.length || !window.IntersectionObserver) return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('is-visible');
        observer.unobserve(entry.target);
      });
    },
    { rootMargin: '0px 0px -10% 0px' },
  );

  sections.forEach((section, i) => {
    // The first section is above the fold on load; fading it in would just
    // look like the page is slow.
    if (i === 0) return;
    section.classList.add('js-reveal');
    observer.observe(section);
  });
});

// ---------------------------------------------------------------------------
// Conference clock. Everything time-based below asks this rather than
// Date.now(), so a page rendered with ?now=... (DEBUG only; it lands in
// <html data-now>) keeps ticking from that moment instead of from today.
// ---------------------------------------------------------------------------
const djcClock = (() => {
  const preset = document.documentElement.getAttribute('data-now');
  let offset = preset ? Date.parse(preset) - Date.now() : 0;
  if (isNaN(offset)) offset = 0;
  return () => Date.now() + offset;
})();

// Offline support: production pages carry <html data-sw="/sw.js">.
if ('serviceWorker' in navigator) {
  const swUrl = document.documentElement.getAttribute('data-sw');
  if (swUrl) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register(swUrl).catch(() => {});
    });
  }
}

// ---------------------------------------------------------------------------
// "Install the app" (modules/install_button.html). Chromium browsers announce
// that the site can be installed with beforeinstallprompt; the event is kept
// so the button can open the install dialog later. Safari on iOS has no such
// event, so there the button explains the Share-menu route instead. The
// listener is added here, at the top level, rather than on DOMContentLoaded:
// the event can fire early and is not repeated.
// ---------------------------------------------------------------------------
(() => {
  let deferred = null;
  const standalone = () =>
    window.matchMedia('(display-mode: standalone)').matches ||
    navigator.standalone === true ||
    'previewStandalone' in document.documentElement.dataset; // DEBUG bar
  const ios =
    /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

  const show = (visible) => {
    document.querySelectorAll('[data-install]').forEach((btn) => {
      btn.hidden = !visible;
    });
  };

  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault(); // keep Chrome's own mini-infobar out of the way
    deferred = event;
    show(true);
  });

  window.addEventListener('appinstalled', () => {
    deferred = null;
    show(false);
  });

  document.addEventListener('DOMContentLoaded', () => {
    if (standalone()) return;
    if (deferred || ios) show(true);
    document.querySelectorAll('[data-install]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (deferred) {
          deferred.prompt();
          deferred.userChoice.finally(() => {
            deferred = null; // a prompt can only be shown once
            show(false);
          });
        } else if (ios) {
          const hint = btn.parentElement.querySelector('[data-install-hint]');
          if (hint) hint.hidden = !hint.hidden;
        }
      });
    });
  });
})();

// ---------------------------------------------------------------------------
// "My schedule": starred sessions, kept in this browser only. The stars are
// in the markup but hidden, since without this script they could do nothing.
// ---------------------------------------------------------------------------
const djcStars = (() => {
  const KEY = 'djceu27:starred';

  const read = () => {
    try {
      const stored = JSON.parse(localStorage.getItem(KEY) || '[]');
      return Array.isArray(stored) ? stored : [];
    } catch (e) {
      return [];
    }
  };

  const write = (codes) => {
    try {
      localStorage.setItem(KEY, JSON.stringify(codes));
    } catch (e) {} // storage blocked: the star still works for this page view
  };

  let codes = read();
  const has = (code) => codes.includes(code);
  return {
    has,
    toggle(code) {
      codes = has(code) ? codes.filter((c) => c !== code) : [...codes, code];
      write(codes);
    },
    all: () => codes.slice(),
  };
})();

document.addEventListener('DOMContentLoaded', () => {
  const buttons = document.querySelectorAll('[data-star]');
  if (!buttons.length) return;
  const schedule = document.querySelector('[data-schedule]');
  const filter = document.querySelector('[data-filter-mine]');
  const myCalendar = document.querySelector('[data-my-calendar]');
  const empty = document.querySelector('[data-mine-empty]');
  const noMatch = document.querySelector('[data-filter-empty]');
  const typeButtons = [...document.querySelectorAll('[data-filter-type]')];
  const state = { mine: false, type: '' };

  const applyFilters = () => {
    if (!schedule) return;
    const cards = [...schedule.querySelectorAll('.session-card')];
    cards.forEach((card) => {
      const typeOk = !state.type || card.classList.contains(`session-card--${state.type}`);
      const mineOk = !state.mine || card.classList.contains('is-starred');
      card.classList.toggle('is-out', !(typeOk && mineOk));
    });
    const filtering = state.mine || Boolean(state.type);
    schedule.classList.toggle('is-filtering', filtering);
    const mineEmpty = state.mine && djcStars.all().length === 0;
    if (empty) empty.hidden = !mineEmpty;
    if (noMatch) noMatch.hidden = !filtering || mineEmpty || cards.some((card) => !card.classList.contains('is-out'));
  };

  const render = () => {
    buttons.forEach((btn) => {
      const on = djcStars.has(btn.getAttribute('data-star'));
      btn.setAttribute('aria-pressed', String(on));
      btn.title = on ? 'Remove from my schedule' : 'Add to my schedule';
      const card = btn.closest('[data-code]');
      if (card) card.classList.toggle('is-starred', on);
    });
    const mine = djcStars.all();
    document.querySelectorAll('[data-star-count]').forEach((el) => {
      el.textContent = String(mine.length);
    });
    if (myCalendar) {
      myCalendar.hidden = mine.length === 0;
      myCalendar.href = `${myCalendar.pathname}?talks=${encodeURIComponent(mine.join(','))}`;
    }
    applyFilters();
  };

  buttons.forEach((btn) => {
    btn.hidden = false;
    btn.addEventListener('click', () => {
      djcStars.toggle(btn.getAttribute('data-star'));
      render();
    });
  });

  const params = new URLSearchParams(window.location.search);

  if (filter && schedule) {
    const setMine = (on) => {
      state.mine = on;
      filter.setAttribute('aria-pressed', String(on));
      render();
    };
    filter.hidden = false;
    filter.addEventListener('click', () => setMine(!state.mine));
    // ?mine: the companion's "My schedule" tab.
    if (params.has('mine')) setMine(true);
  }

  const setType = (type) => {
    state.type = type;
    typeButtons.forEach((btn) => btn.setAttribute('aria-pressed', String(btn.dataset.filterType === type)));
    applyFilters();
  };
  typeButtons.forEach((btn) => {
    btn.hidden = false;
    btn.addEventListener('click', () => setType(state.type === btn.dataset.filterType ? '' : btn.dataset.filterType));
  });
  if (typeButtons.some((btn) => btn.dataset.filterType === params.get('type'))) setType(params.get('type'));

  render();
});

// ---------------------------------------------------------------------------
// During the conference: mark what is on now and what is over, and let the
// schedule jump to the current slot. Re-checked every 30 seconds.
// ---------------------------------------------------------------------------
document.addEventListener('DOMContentLoaded', () => {
  const timed = [...document.querySelectorAll('[data-start][data-end]')];
  if (!timed.length) return;
  const jump = document.querySelector('[data-jump-now]');
  const DAY = 86400000;
  // In the installed app during the conference, the schedule opens at the
  // current slot, unless the link already points somewhere (#day-thu).
  let jumpOnLoad =
    document.documentElement.classList.contains('is-companion') &&
    !window.location.hash;

  const update = () => {
    const now = djcClock();
    let current = null;
    let upcoming = null;
    timed.forEach((el) => {
      const start = Date.parse(el.getAttribute('data-start'));
      const end = Date.parse(el.getAttribute('data-end'));
      const live = start <= now && now < end;
      el.classList.toggle('is-now', live);
      el.classList.toggle('is-over', now >= end);
      const badge = el.querySelector('.session-live');
      if (badge) badge.hidden = !live;
      if (live && !current) current = el;
      if (start > now && (!upcoming || start < upcoming.start)) {
        upcoming = { el, start };
      }
    });
    if (jump) {
      const target = current || (upcoming && upcoming.el);
      // Only offer the jump while the conference is running.
      const first = Date.parse(timed[0].getAttribute('data-start'));
      const last = Date.parse(timed[timed.length - 1].getAttribute('data-end'));
      jump.hidden = !target || now < first - DAY || now > last;
      jump.onclick = () => {
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
      };
      if (jumpOnLoad && !jump.hidden) target.scrollIntoView({ block: 'center' });
      jumpOnLoad = false;
    }
  };

  update();
  setInterval(update, 30000);
});

// The home page during the conference, from the <script id="live-sessions">
// JSON the server embeds: every [data-live-now] panel (the hero's, and the
// companion's) gets what is on now, or up next, in each room; the
// companion's [data-my-next] list gets the next starred sessions.
document.addEventListener('DOMContentLoaded', () => {
  const panels = document.querySelectorAll('[data-live-now]');
  const mine = document.querySelector('[data-my-next]');
  const mineEmpty = document.querySelector('[data-my-next-empty]');
  const source = document.getElementById('live-sessions');
  if (!source || (!panels.length && !mine)) return;
  let sessions;
  try {
    sessions = JSON.parse(source.textContent);
  } catch (e) {
    return;
  }
  const rooms = [...new Set(sessions.map((s) => s.room))];
  const MY_NEXT = 3;

  const innsbruck = (iso, options) =>
    new Date(iso).toLocaleString(
      'en-GB',
      Object.assign({ timeZone: 'Europe/Vienna' }, options),
    );
  // "14:30" today, "Thu 14:30" on another day.
  const when = (iso, now) => {
    const time = innsbruck(iso, { hour: '2-digit', minute: '2-digit' });
    const day = (t) => innsbruck(t, { year: 'numeric', month: '2-digit', day: '2-digit' });
    return day(iso) === day(now) ? time : `${innsbruck(iso, { weekday: 'short' })} ${time}`;
  };

  const item = (label, isLive, s) => {
    const li = document.createElement('li');
    li.className = `live-item live-item--${isLive ? 'now' : 'next'}`;
    const tag = document.createElement('span');
    tag.className = 'live-tag';
    tag.textContent = label;
    const link = document.createElement('a');
    link.href = s.url;
    link.textContent = s.title;
    const meta = document.createElement('span');
    meta.className = 'live-meta';
    meta.textContent = [s.room, s.speakers].filter(Boolean).join(' · ');
    li.append(tag, link, meta);
    return li;
  };

  const isLive = (s, now) => Date.parse(s.start) <= now && now < Date.parse(s.end);

  const render = () => {
    const now = djcClock();
    // Rebuilt per panel: a DOM node can only be in one place.
    panels.forEach((panel) => {
      const list = document.createElement('ul');
      list.className = 'live-list';
      rooms.forEach((room) => {
        const inRoom = sessions.filter((s) => s.room === room);
        const live = inRoom.find((s) => isLive(s, now));
        const next = inRoom.find((s) => Date.parse(s.start) > now);
        if (live) list.append(item('On now', true, live));
        else if (next) list.append(item(`Next · ${when(next.start, now)}`, false, next));
      });
      // Nothing left anywhere: keep the panel's own message.
      if (list.children.length) panel.replaceChildren(list);
    });

    if (mine) {
      const next = sessions
        .filter((s) => djcStars.has(s.code) && Date.parse(s.end) > now)
        .slice(0, MY_NEXT);
      mine.replaceChildren(
        ...next.map((s) =>
          item(isLive(s, now) ? 'On now' : when(s.start, now), isLive(s, now), s),
        ),
      );
      if (mineEmpty) mineEmpty.hidden = next.length > 0;
    }
  };

  render();
  setInterval(render, 30000);
});

// Countdown to the first morning, in the home page hero.
document.addEventListener('DOMContentLoaded', () => {
  const box = document.querySelector('[data-countdown]');
  if (!box) return;
  const target = Date.parse(box.getAttribute('data-countdown'));
  if (isNaN(target)) return;
  const parts = {};
  box.querySelectorAll('[data-unit]').forEach((el) => {
    parts[el.getAttribute('data-unit')] = el;
    el.parentElement.hidden = false;
  });
  // A screen reader would announce every second; the label says what it is.
  box.setAttribute('aria-live', 'off');
  const pad = (n) => String(n).padStart(2, '0');

  const tick = () => {
    const left = Math.max(0, Math.floor((target - djcClock()) / 1000));
    parts.days.textContent = String(Math.floor(left / 86400));
    parts.hours.textContent = pad(Math.floor((left % 86400) / 3600));
    parts.minutes.textContent = pad(Math.floor((left % 3600) / 60));
    parts.seconds.textContent = pad(left % 60);
  };

  tick();
  setInterval(tick, 1000);
});

// Talk pages: the native share sheet where there is one, and copy-link.
document.addEventListener('DOMContentLoaded', () => {
  const box = document.querySelector('.share-buttons');
  if (!box) return;
  const url = box.getAttribute('data-share-url');
  const text = box.getAttribute('data-share-text');

  const native = box.querySelector('[data-share-native]');
  if (native && navigator.share) {
    native.hidden = false;
    native.addEventListener('click', () => {
      navigator.share({ title: document.title, text, url }).catch(() => {});
    });
  }

  const copy = box.querySelector('[data-copy-link]');
  if (copy && navigator.clipboard) {
    copy.hidden = false;
    copy.addEventListener('click', () => {
      navigator.clipboard.writeText(url).then(() => {
        copy.textContent = 'Copied!';
        setTimeout(() => {
          copy.textContent = 'Copy link';
        }, 2000);
      });
    });
  }
});

// Talk pages: the recording. The link loads nothing from YouTube but its
// thumbnail; a click swaps in the youtube-nocookie player, already playing.
// The site's Referrer-Policy is same-origin, and YouTube refuses to play an
// embed that arrives with no referrer (error 153), so the iframe sends its
// origin.
document.addEventListener('DOMContentLoaded', () => {
  const player = document.querySelector('.talk-video-player');
  if (!player) return;
  player.addEventListener('click', (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) return;
    event.preventDefault();
    const frame = document.createElement('iframe');
    frame.src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(player.dataset.video)}?autoplay=1&rel=0`;
    frame.title = player.dataset.title || 'Recording';
    frame.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
    frame.allowFullscreen = true;
    frame.referrerPolicy = 'strict-origin-when-cross-origin';
    player.replaceWith(frame);
    frame.focus();
  });
});

// ---------------------------------------------------------------------------
// Badge maker (/information/badge/). Drawn on a canvas from the form; the
// photo is read locally and never uploaded. Mirrors the talk share cards that
// fetch_schedule draws, so attendee and speaker posts look like one family.
// ---------------------------------------------------------------------------
document.addEventListener('DOMContentLoaded', () => {
  const root = document.querySelector('[data-badge]');
  if (!root) return;
  const canvas = root.querySelector('canvas');
  const ctx = canvas.getContext('2d');
  const form = {
    name: root.querySelector('[name="name"]'),
    role: root.querySelector('[name="role"]'),
    photo: root.querySelector('[name="photo"]'),
  };
  const mountain = new Image();
  let photo = null;
  const INK = '#191919';
  const PAPER = '#e6e5e7';
  const MUTED = '#b0b0b0';
  const ACCENT = '#d05b62';

  const shape = () => {
    const checked = root.querySelector('[name="shape"]:checked');
    return checked ? checked.value : 'wide';
  };

  // Sets ctx.font to the largest size at which `text` fits in `width`.
  const fitFont = (text, font, max, min, width) => {
    let size = max;
    for (; size > min; size -= 2) {
      ctx.font = font(size);
      if (ctx.measureText(text).width <= width) break;
    }
    ctx.font = font(size);
  };

  const circle = (x, y, d) => {
    ctx.beginPath();
    ctx.arc(x + d / 2, y + d / 2, d / 2, 0, Math.PI * 2);
  };

  const draw = () => {
    const square = shape() === 'square';
    const W = square ? 1080 : 1200;
    const H = square ? 1080 : 630;
    const M = 72;
    canvas.width = W;
    canvas.height = H;
    ctx.fillStyle = INK;
    ctx.fillRect(0, 0, W, H);

    if (mountain.complete && mountain.naturalWidth) {
      const mh = (mountain.naturalHeight * W) / mountain.naturalWidth;
      ctx.globalAlpha = 0.45;
      ctx.drawImage(mountain, 0, H - mh, W, mh);
      ctx.globalAlpha = 1;
    }

    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = ACCENT;
    ctx.font = '38px Anton, sans-serif';
    ctx.fillText('DJANGOCON EUROPE 2027', M, M + 30);

    let y = square ? 330 : 230;
    if (photo) {
      const d = square ? 220 : 170;
      const px = square ? M : W - M - d;
      const py = square ? 150 : 140;
      const s = Math.min(photo.width, photo.height);
      ctx.save();
      circle(px, py, d);
      ctx.clip();
      ctx.drawImage(photo, (photo.width - s) / 2, (photo.height - s) / 2, s, s, px, py, d, d);
      ctx.restore();
      ctx.strokeStyle = ACCENT;
      ctx.lineWidth = 5;
      circle(px, py, d);
      ctx.stroke();
      if (square) y = py + d + 130;
    }

    const textWidth = W - 2 * M - (photo && !square ? 210 : 0);
    const headline = `I'M ${form.role.value}`;
    ctx.fillStyle = PAPER;
    fitFont(headline, (size) => `${size}px Anton, sans-serif`, square ? 120 : 104, 48, textWidth);
    ctx.fillText(headline, M, y);

    const name = form.name.value.trim();
    if (name) {
      fitFont(name, (size) => `700 ${size}px Lato, sans-serif`, 56, 28, textWidth);
      ctx.fillText(name, M, y + 80);
    }
    ctx.fillStyle = MUTED;
    ctx.font = '30px Lato, sans-serif';
    ctx.fillText('Innsbruck · 17–21 February 2027', M, y + (name ? 136 : 80));

    ctx.fillStyle = PAPER;
    ctx.font = '700 28px Lato, sans-serif';
    ctx.textAlign = 'right';
    ctx.fillText('#DjangoConEurope · 2027.djangocon.eu', W - M, H - 44);
    ctx.textAlign = 'left';
  };

  const filename = () => {
    const slug = form.name.value
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '');
    return `djangocon-europe-2027${slug ? `-${slug}` : ''}.png`;
  };

  root.querySelector('[data-badge-download]').addEventListener('click', () => {
    const link = document.createElement('a');
    link.download = filename();
    link.href = canvas.toDataURL('image/png');
    link.click();
  });

  const share = root.querySelector('[data-badge-share]');
  if (navigator.canShare && canvas.toBlob) {
    share.hidden = false;
    share.addEventListener('click', () => {
      canvas.toBlob((blob) => {
        const file = new File([blob], filename(), { type: 'image/png' });
        if (!navigator.canShare({ files: [file] })) return;
        navigator
          .share({
            files: [file],
            text: 'See you at #DjangoConEurope 2027 in Innsbruck! https://2027.djangocon.eu/',
          })
          .catch(() => {});
      });
    });
  }

  form.photo.addEventListener('change', () => {
    const file = form.photo.files && form.photo.files[0];
    if (!file) {
      photo = null;
      draw();
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        photo = img;
        draw();
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
  root.addEventListener('input', draw);
  root.addEventListener('change', draw);

  mountain.onload = draw;
  mountain.src = root.getAttribute('data-mountain');
  // Canvas text does not wait for web fonts; draw again once they are in.
  Promise.all([
    document.fonts.load('38px Anton'),
    document.fonts.load('700 40px Lato'),
    document.fonts.load('30px Lato'),
  ])
    .catch(() => {})
    .then(draw);
  draw();
});
