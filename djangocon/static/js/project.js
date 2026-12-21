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

      try {
        localStorage.setItem('theme', next);
      } catch (e) {}
      sync();
    });
  });

  sync();
});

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

  const RANGE = 0.7;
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
    if (i === 0) return;
    section.classList.add('js-reveal');
    observer.observe(section);
  });
});

document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('[data-travel-modes]').forEach((box, n) => {
    const panels = [...box.querySelectorAll(':scope > .travel-mode')];
    if (panels.length < 2) return;

    const list = document.createElement('div');
    list.className = 'travel-tabs';
    list.setAttribute('role', 'tablist');
    list.setAttribute('aria-label', 'How are you travelling?');

    const tabs = panels.map((panel, i) => {
      const heading = panel.querySelector('h4');
      const icon = panel.querySelector('.travel-mode-icon svg');
      const tab = document.createElement('button');
      tab.type = 'button';
      tab.className = 'travel-tab';
      tab.id = `travel-tab-${n}-${i}`;
      tab.setAttribute('role', 'tab');
      panel.id = panel.id || `travel-panel-${n}-${i}`;
      tab.setAttribute('aria-controls', panel.id);
      if (icon) {
        const clone = icon.cloneNode(true);
        clone.setAttribute('aria-hidden', 'true');
        tab.append(clone);
      }
      const label = document.createElement('span');
      label.textContent = heading ? heading.textContent : '';
      tab.append(label);
      panel.setAttribute('role', 'tabpanel');
      panel.setAttribute('aria-labelledby', tab.id);
      panel.tabIndex = 0;
      list.append(tab);
      return tab;
    });

    const select = (index, focus) => {
      tabs.forEach((tab, i) => {
        const on = i === index;
        tab.setAttribute('aria-selected', String(on));
        tab.tabIndex = on ? 0 : -1;
        panels[i].hidden = !on;
      });
      if (focus) tabs[index].focus();
    };

    tabs.forEach((tab, i) => {
      tab.addEventListener('click', () => select(i));
      tab.addEventListener('keydown', (event) => {
        const keys = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 };
        if (!(event.key in keys)) return;
        event.preventDefault();
        select((keys[event.key] + tabs.length) % tabs.length, true);
      });
    });

    const fromHash = () => {
      const id = decodeURIComponent(location.hash.slice(1));
      const target = id && document.getElementById(id);
      const index = target ? panels.findIndex((panel) => panel.contains(target)) : -1;
      if (index < 0) return false;
      select(index);
      list.scrollIntoView({ block: 'start' });
      return true;
    };

    box.prepend(list);
    box.classList.add('is-tabbed');
    if (!fromHash()) select(0);
    window.addEventListener('hashchange', fromHash);
  });
});

document.addEventListener('DOMContentLoaded', () => {
  const cards = document.querySelectorAll('.transport-card');
  if (!cards.length || !window.IntersectionObserver) return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

  const observer = new IntersectionObserver(
    (entries) => {
      entries
        .filter((entry) => entry.isIntersecting)
        .forEach((entry, i) => {
          const card = entry.target;
          card.style.animationDelay = `${i * 70}ms`;
          card.classList.replace('is-pending', 'is-revealed');
          card.addEventListener(
            'animationend',
            () => {
              card.classList.remove('is-revealed');
              card.style.animationDelay = '';
            },
            { once: true },
          );
          observer.unobserve(card);
        });
    },
    { rootMargin: '0px 0px -10% 0px' },
  );

  cards.forEach((card) => {
    card.classList.add('is-pending');
    observer.observe(card);
  });
});

const djcClock = (() => {
  const preset = document.documentElement.getAttribute('data-now');
  let offset = preset ? Date.parse(preset) - Date.now() : 0;
  if (isNaN(offset)) offset = 0;
  return () => Date.now() + offset;
})();

if ('serviceWorker' in navigator) {
  const swUrl = document.documentElement.getAttribute('data-sw');
  if (swUrl) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register(swUrl).catch(() => {});
    });
  }
}

(() => {
  let deferred = null;
  const standalone = () =>
    window.matchMedia('(display-mode: standalone)').matches ||
    navigator.standalone === true ||
    'previewStandalone' in document.documentElement.dataset;
  const ios =
    /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

  const show = (visible) => {
    document.querySelectorAll('[data-install]').forEach((btn) => {
      btn.hidden = !visible;
    });
  };

  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault();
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
            deferred = null;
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
    } catch (e) {}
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
  const calendars = [...document.querySelectorAll('[data-calendar]')].map((link) => ({
    link,
    base: link.getAttribute('href'),
  }));
  const calendarScope = document.querySelector('[data-calendar-scope]');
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
    const onlyMine = state.mine && mine.length > 0;
    const picks = onlyMine ? `?talks=${encodeURIComponent(mine.join(','))}` : '';
    calendars.forEach(({ link, base }) => {
      link.href = base + picks;
    });
    if (calendarScope) {
      calendarScope.textContent = onlyMine ? `Only the ${mine.length} in my schedule` : 'Every session';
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

document.addEventListener('DOMContentLoaded', () => {
  const menu = document.querySelector('[data-calendar-menu]');
  if (!menu) return;
  const close = (refocus) => {
    if (!menu.open) return;
    menu.open = false;
    if (refocus) menu.querySelector('summary').focus();
  };
  document.addEventListener('click', (event) => {
    if (!menu.contains(event.target) || event.target.closest('a')) close(false);
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') close(menu.contains(document.activeElement));
  });
});

document.addEventListener('DOMContentLoaded', () => {
  const timed = [...document.querySelectorAll('[data-start][data-end]')].map((el) => ({
    el,
    start: Date.parse(el.getAttribute('data-start')),
    end: Date.parse(el.getAttribute('data-end')),
  }));
  if (!timed.length) return;
  const jump = document.querySelector('[data-jump-now]');
  const DAY = 86400000;
  const first = Math.min(...timed.map((row) => row.start));
  const last = Math.max(...timed.map((row) => row.end));

  const navigation = performance.getEntriesByType('navigation')[0];
  let jumpOnLoad =
    document.documentElement.dataset.phase === 'during' &&
    !window.location.hash &&
    !(navigation && navigation.type === 'back_forward');

  const target = (now) => {
    const shown = timed.filter((row) => row.el.getClientRects().length > 0);
    const live = shown.filter((row) => row.start <= now && now < row.end);
    const pool = live.length ? live : shown.filter((row) => row.start > now);
    if (!pool.length) return null;
    const starts = pool.map((row) => row.start);
    const pick = live.length ? Math.max(...starts) : Math.min(...starts);
    return pool.find((row) => row.start === pick).el;
  };

  const update = () => {
    const now = djcClock();
    timed.forEach(({ el, start, end }) => {
      const live = start <= now && now < end;
      el.classList.toggle('is-now', live);
      el.classList.toggle('is-over', now >= end);
      const badge = el.querySelector('.session-live');
      if (badge) badge.hidden = !live;
    });
    if (!jump) return;
    const el = target(now);
    jump.hidden = !el || now < first - DAY || now > last;
    if (jumpOnLoad && !jump.hidden) el.scrollIntoView({ block: 'center' });
    jumpOnLoad = false;
  };

  if (jump) {
    jump.addEventListener('click', () => {
      const el = target(djcClock());
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
  }

  update();
  setInterval(update, 30000);
});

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

    panels.forEach((panel) => {
      const list = document.createElement('ul');
      list.className = 'live-list';
      rooms.forEach((room) => {
        const inRoom = sessions.filter((s) => s.room === room);
        const live = inRoom.find((s) => isLive(s, now));
        const next = inRoom.find((s) => Date.parse(s.start) > now);
        if (live) list.append(item('On now', true, live));
        if (next) list.append(item(`Next · ${when(next.start, now)}`, false, next));
      });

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

document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('[data-sponsor-more]').forEach((btn) => {
    const text = btn.previousElementSibling;
    const isOpen = () => text.classList.contains('is-open');

    const setOpen = (open) => {
      text.classList.toggle('is-open', open);
      btn.textContent = open ? 'Read less' : 'Read more';
      btn.setAttribute('aria-label', `${btn.textContent} about ${btn.dataset.sponsorMore}`);
    };
    const sync = () => {
      if (!isOpen()) btn.hidden = text.scrollHeight <= text.clientHeight;
    };

    btn.addEventListener('click', () => setOpen(!isOpen()));
    text.addEventListener('focusin', () => setOpen(true));
    setOpen(false);
    sync();
    if ('ResizeObserver' in window) new ResizeObserver(sync).observe(text);
  });
});

const opensInPlace = (event) => !(event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0);

function embedYouTube(target, video, title) {
  const frame = document.createElement('iframe');
  frame.src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(video)}?autoplay=1&rel=0`;
  frame.title = title;
  frame.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
  frame.allowFullscreen = true;
  frame.referrerPolicy = 'strict-origin-when-cross-origin';
  target.replaceWith(frame);
  frame.focus();
}

document.addEventListener('DOMContentLoaded', () => {
  const player = document.querySelector('.talk-video-player');
  if (!player) return;
  player.addEventListener('click', (event) => {
    if (!opensInPlace(event)) return;
    event.preventDefault();
    embedYouTube(player, player.dataset.video, player.dataset.title || 'Recording');
  });
});

document.addEventListener('DOMContentLoaded', () => {
  const root = document.querySelector('[data-trailer]');
  if (!root) return;
  const screen = root.querySelector('[data-trailer-screen]');
  const loop = root.querySelector('[data-trailer-loop]');
  const toggle = root.querySelector('[data-trailer-toggle]');
  const play = root.querySelector('[data-trailer-play]');

  // The loop only starts by itself on screen, and never for visitors who asked
  // for less motion or less data; the button plays it for them on request.
  let wanted =
    !window.matchMedia('(prefers-reduced-motion: reduce)').matches && !navigator.connection?.saveData;
  let visible = false;
  let embedded = false;
  const start = () => {
    if (!embedded) loop.play().catch(() => {});
  };
  const sync = () => {
    const playing = !loop.paused;
    screen.classList.toggle('is-playing', playing);
    toggle.textContent = playing ? '❚❚ Pause' : '▶ Play';
    toggle.setAttribute('aria-label', playing ? 'Pause the 2026 clip' : 'Play the 2026 clip');
  };
  loop.addEventListener('play', sync);
  loop.addEventListener('pause', sync);
  toggle.hidden = false;
  sync();

  toggle.addEventListener('click', () => {
    wanted = loop.paused;
    if (wanted) start();
    else loop.pause();
  });

  if ('IntersectionObserver' in window) {
    new IntersectionObserver(
      ([entry]) => {
        visible = entry.isIntersecting;
        if (visible && wanted) start();
        else if (!visible) loop.pause();
      },
      { threshold: 0.25 },
    ).observe(screen);
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) loop.pause();
    else if (visible && wanted) start();
  });

  play.addEventListener('click', (event) => {
    if (!opensInPlace(event)) return;
    event.preventDefault();
    embedded = true;
    loop.pause();
    screen.querySelectorAll('.trailer-osd').forEach((label) => label.remove());
    screen.classList.remove('is-playing');
    embedYouTube(loop, play.dataset.video, play.dataset.title);
  });
});

document.addEventListener('DOMContentLoaded', () => {
  const root = document.querySelector('[data-badge]');
  if (!root) return;
  const facts = root.dataset;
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
    ctx.fillText(facts.eventName.toUpperCase(), M, M + 30);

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
    ctx.fillText(facts.eventWhen, M, y + (name ? 136 : 80));

    ctx.fillStyle = PAPER;
    ctx.font = '700 28px Lato, sans-serif';
    ctx.textAlign = 'right';
    ctx.fillText(`#DjangoConEurope · ${facts.eventDomain}`, W - M, H - 44);
    ctx.textAlign = 'left';
  };

  const slugify = (text) =>
    text
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '');

  const filename = () => {
    const slug = slugify(form.name.value);
    return `${slugify(facts.eventName)}${slug ? `-${slug}` : ''}.png`;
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
            text: facts.eventShare,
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

  Promise.all([
    document.fonts.load('38px Anton'),
    document.fonts.load('700 40px Lato'),
    document.fonts.load('30px Lato'),
  ])
    .catch(() => {})
    .then(draw);
  draw();
});
