(() => {
  const body = document.body;
  const source = document.getElementById('screen-rows');
  if (!source || !('screen' in body.dataset)) return;

  const DAY = 86400000;
  const SLIDE_SECONDS = 12;
  const SPONSOR_SECONDS = 8;
  const SPONSORS_BETWEEN = 3;
  const REFRESH_SECONDS = 60;

  const isSession = (row) => row.kind === 'session';
  let rows = [];
  let lightning = [];
  const load = (json) => {
    const parsed = JSON.parse(json);
    parsed.forEach((row) => {
      row.startAt = Date.parse(row.start);
      row.endAt = Date.parse(row.end);
    });
    parsed.sort((a, b) => a.startAt - b.startAt);
    rows = parsed;
    lightning = rows.filter((row) => row.lightning);
  };
  try {
    load(source.textContent);
  } catch (e) {
    return;
  }

  const preset = document.documentElement.dataset.now;
  const offset = (preset && Date.parse(preset) - Date.now()) || 0;
  const clock = () => Date.now() + offset;

  const formatter = (options) =>
    new Intl.DateTimeFormat(
      'en-GB',
      Object.assign({ timeZone: body.dataset.timeZone }, options),
    );
  const parts = (format, moment) =>
    Object.fromEntries(format.formatToParts(moment).map((part) => [part.type, part.value]));
  const clockFormat = formatter({ hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  const dateFormat = formatter({ weekday: 'long', day: 'numeric', month: 'long' });
  const shortDayFormat = formatter({ weekday: 'short' });
  const keyFormat = formatter({ year: 'numeric', month: '2-digit', day: '2-digit' });

  const time = (moment) => {
    const { hour, minute } = parts(clockFormat, moment);
    return `${hour}:${minute}`;
  };
  const dayKey = (moment) => {
    const { year, month, day } = parts(keyFormat, moment);
    return `${year}-${month}-${day}`;
  };
  const dayNumber = (key) => Math.round(Date.parse(`${key}T00:00:00Z`) / DAY);
  const daysAhead = (moment, now) => dayNumber(dayKey(moment)) - dayNumber(dayKey(now));

  const dayName = (moment, now) => {
    const ahead = daysAhead(moment, now);
    if (ahead === 0) return 'Today';
    if (ahead === 1) return 'Tomorrow';
    return parts(shortDayFormat, moment).weekday;
  };
  const first = dayNumber(body.dataset.start);
  const last = dayNumber(body.dataset.end);
  const sprints = dayNumber(body.dataset.sprintsStart);
  const dayLabel = (now) => {
    const { weekday, day, month } = parts(dateFormat, now);
    const today = dayNumber(dayKey(now));
    let label = `${weekday} ${day} ${month}`;
    if (today >= first && today <= last) {
      label += ` · Day ${today - first + 1} of ${last - first + 1}`;
      if (today >= sprints) label += ' · Sprints';
    }
    return label;
  };

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  const isLive = (row, now) => row.startAt <= now && now < row.endAt;

  const kindLabel = (row) => {
    if (isSession(row)) return row.type || 'Session';
    return row.kind === 'break' ? 'Break' : 'Everyone';
  };

  const card = (row, now) => {
    const live = isLive(row, now);
    const node = el('article', 'screen-card');
    node.classList.toggle('screen-card--now', live);
    node.classList.toggle('screen-card--keynote', row.type === 'Keynote');
    node.classList.toggle('screen-card--wide', !isSession(row));
    const head = el('p', 'screen-card-head');
    head.append(el('span', 'screen-card-type', kindLabel(row)));
    if (isSession(row)) head.append(el('span', 'screen-card-room', row.room));
    head.append(el('span', 'screen-card-time', `${time(row.startAt)}–${time(row.endAt)}`));
    node.append(head, el('h3', 'screen-card-title', row.title));
    const detail = row.speakers || row.where;
    if (detail) node.append(el('p', 'screen-card-detail', detail));
    return node;
  };

  const MAX_UPCOMING = 4;
  const MAX_UPCOMING_UPRIGHT = 7;
  const upright = window.matchMedia('(orientation: portrait)');
  const programme = document.querySelector('.screen-programme');
  const list = document.querySelector('[data-screen-slots]');
  const done = document.querySelector('[data-screen-done]');
  const rooms = [...document.querySelectorAll('[data-screen-room]')].map(
    (node) => node.dataset.screenRoom,
  );
  programme.style.setProperty('--rooms', String(rooms.length || 1));

  const pick = (now) => {
    const live = rows.filter((row) => isLive(row, now));
    const most = upright.matches ? MAX_UPCOMING_UPRIGHT : MAX_UPCOMING;
    const upcoming = [];
    rows
      .filter((row) => row.startAt > now)
      .some((row) => {
        const last = upcoming[upcoming.length - 1];
        if (last && last.startAt === row.startAt) {
          last.rows.push(row);
          return false;
        }
        if (upcoming.length === most) return true;
        upcoming.push({ startAt: row.startAt, rows: [row] });
        return false;
      });
    return { live, upcoming };
  };

  const signature = ({ live, upcoming }, now) =>
    [
      dayKey(now),
      live.map((row) => row.start + row.title).join(','),
      upcoming.map((slot) => slot.startAt).join(','),
    ].join('|');

  const slot = (label, day, items, now) => {
    const node = el('section', 'screen-slot');
    const head = el('p', 'screen-slot-label');
    if (day) head.append(el('span', 'screen-slot-day', day));
    head.append(el('span', 'screen-slot-time', label));
    const cards = el('div', 'screen-slot-cards');
    const inRoomOrder = (a, b) => rooms.indexOf(a.room) - rooms.indexOf(b.room);
    [...items.filter(isSession)].sort(inRoomOrder).forEach((row) => {
      const item = card(row, now);
      item.style.setProperty('--room', String(rooms.indexOf(row.room) + 1));
      cards.append(item);
    });
    items
      .filter((row) => !isSession(row))
      .forEach((row) => cards.append(card(row, now)));
    node.append(head, cards);
    return node;
  };

  const draw = ({ live, upcoming }, now) => {
    const shown = [];
    if (live.length) {
      const node = slot('Now', '', live, now);
      node.classList.add('screen-slot--now');
      shown.push(node);
    }
    upcoming.forEach(({ startAt, rows: items }) => {
      const day = daysAhead(startAt, now) === 0 ? '' : dayName(startAt, now);
      shown.push(slot(time(startAt), day, items, now));
    });
    list.replaceChildren(...shown);
    while (list.children.length > 1 && list.scrollHeight > list.clientHeight) {
      list.lastElementChild.remove();
    }
    programme.classList.toggle(
      'screen-programme--quiet',
      !list.querySelector('.screen-card:not(.screen-card--wide)'),
    );
    done.hidden = shown.length > 0;
  };

  const slides = [...document.querySelectorAll('[data-screen-slide]')];
  const lightningWhen = document.querySelector('[data-screen-lightning-when]');
  const sponsors = slides.filter((node) => node.dataset.screenSlide === 'sponsor');
  let slide = null;
  let slideSince = 0;
  let lastInfo = null;
  let sponsor = -1;
  let sponsorRun = 0;

  const rotate = (now) => {
    const upcoming = lightning.find((row) => row.startAt > now);
    if (lightningWhen) {
      lightningWhen.textContent = upcoming
        ? `${dayName(upcoming.startAt, now)} at ${time(upcoming.startAt)}`
        : '';
    }
    const info = slides.filter(
      (node) =>
        node.dataset.screenSlide !== 'sponsor' &&
        (node.dataset.screenSlide !== 'lightning' || !lightning.length || upcoming),
    );
    if (!info.length && !sponsors.length) return;
    const onSponsor = sponsors.includes(slide);
    const onInfo = info.includes(slide);
    const seconds = onSponsor ? SPONSOR_SECONDS : SLIDE_SECONDS;
    if ((onSponsor || onInfo) && Date.now() - slideSince < seconds * 1000) return;
    // A few sponsors after each info slide, so neither waits long for its turn.
    const toSponsor =
      sponsors.length > 0 &&
      (!info.length || onInfo || (onSponsor && sponsorRun < SPONSORS_BETWEEN));
    if (toSponsor) {
      sponsorRun = onSponsor ? sponsorRun + 1 : 1;
      sponsor = (sponsor + 1) % sponsors.length;
      slide = sponsors[sponsor];
    } else {
      lastInfo = info[(info.indexOf(lastInfo) + 1) % info.length];
      slide = lastInfo;
    }
    slideSince = Date.now();
    slides.forEach((node) => {
      node.classList.toggle('is-active', node === slide);
      node.setAttribute('aria-hidden', String(node !== slide));
    });
  };

  const clockText = document.querySelector('[data-screen-clock]');
  const dayText = document.querySelector('[data-screen-day]');
  let drawn = null;

  const tick = () => {
    const now = clock();
    const hour = time(now);
    if (clockText.textContent !== hour) clockText.textContent = hour;
    const label = dayLabel(now);
    if (dayText.textContent !== label) dayText.textContent = label;

    const picked = pick(now);
    const current = signature(picked, now);
    if (current !== drawn) {
      draw(picked, now);
      drawn = current;
    }
    rotate(now);
  };

  tick();
  setInterval(tick, 1000);

  const redraw = () => {
    drawn = null;
  };
  window.addEventListener('resize', redraw);
  if (document.fonts) document.fonts.ready.then(redraw);

  const DATA = /<script id="screen-rows" type="application\/json">([\s\S]*?)<\/script>/;
  const around = (page) => page.replace(DATA, '');
  let served = null;
  const refresh = () =>
    fetch(window.location.href, { cache: 'no-store' })
      .then((response) => (response.ok ? response.text() : null))
      .then((page) => {
        if (page === null || page === served) return;
        if (served === null) {
          served = page;
          return;
        }
        const data = page.match(DATA);
        if (!data || around(page) !== around(served)) {
          window.location.reload();
          return;
        }
        load(data[1]);
        served = page;
        redraw();
      })
      .catch(() => {});
  refresh();
  setInterval(refresh, REFRESH_SECONDS * 1000);

  const POINTER_SECONDS = 4;
  let pointing = 0;
  const point = () => {
    body.classList.add('is-pointing');
    clearTimeout(pointing);
    pointing = setTimeout(() => body.classList.remove('is-pointing'), POINTER_SECONDS * 1000);
  };
  ['pointermove', 'pointerdown', 'keydown'].forEach((type) =>
    window.addEventListener(type, point),
  );

  const stayAwake = () => {
    if ('wakeLock' in navigator && document.visibilityState === 'visible') {
      navigator.wakeLock.request('screen').catch(() => {});
    }
  };
  stayAwake();
  document.addEventListener('visibilitychange', stayAwake);
})();
