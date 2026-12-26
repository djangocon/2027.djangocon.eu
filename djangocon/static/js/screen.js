(() => {
  const body = document.body;
  const source = document.getElementById('screen-rows');
  const roomsSource = document.getElementById('screen-rooms');
  if (!source || !roomsSource || !('screen' in body.dataset)) return;

  const DAY = 86400000;
  // Long enough to get a phone out and point it at the code.
  const SLIDE_SECONDS = 15;
  const SPONSOR_SECONDS = 8;
  const SPONSORS_BETWEEN = 3;
  const REFRESH_SECONDS = 60;

  const isSession = (row) => row.kind === 'session';
  let rooms = [];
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
    rooms = JSON.parse(roomsSource.textContent);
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
  const setText = (node, text) => {
    if (node.textContent !== text) node.textContent = text;
  };

  const isLive = (row, now) => row.startAt <= now && now < row.endAt;

  // Sessions in the order of their rooms, then what is for everyone.
  const place = (row) => (isSession(row) ? rooms.indexOf(row.room) : rooms.length);
  const inOrder = (a, b) => place(a) - place(b);

  // The bars under what is on, which follow the clock between two drawings.
  let bars = [];

  // What is on: where, until when, what and who. Nothing else is worth the
  // room it would take from the size of the letters.
  const nowBlock = (row) => {
    const node = el('article', 'screen-live');
    node.classList.toggle('screen-live--keynote', row.type === 'Keynote');
    node.classList.toggle('screen-live--everyone', !isSession(row));
    const where = isSession(row) ? row.room : row.kind === 'break' ? 'Break' : 'Everyone';
    const head = el('p', 'screen-live-head');
    head.append(
      el('span', 'screen-live-room', where),
      el('span', 'screen-live-until', `until ${time(row.endAt)}`),
    );
    node.append(head, el('h3', 'screen-live-title', row.title));
    const detail = row.speakers || row.where;
    if (detail) node.append(el('p', 'screen-live-detail', detail));
    const meter = el('div', 'screen-meter');
    const bar = el('span', 'screen-meter-bar');
    meter.append(bar);
    node.append(meter);
    bars.push((now) => {
      const done = (now - row.startAt) / (row.endAt - row.startAt);
      bar.style.setProperty('--done', Math.min(1, Math.max(0, done)).toFixed(4));
    });
    return node;
  };

  // What follows, on one line each: when, what and where.
  const nextRow = (row, now) => {
    const node = el('article', 'screen-up');
    const when = el('p', 'screen-up-when');
    if (daysAhead(row.startAt, now) !== 0) {
      when.append(el('span', 'screen-up-day', dayName(row.startAt, now)));
    }
    when.append(el('span', 'screen-up-time', time(row.startAt)));
    node.append(when, el('h3', 'screen-up-title', row.title));
    if (isSession(row)) node.append(el('p', 'screen-up-room', row.room));
    return node;
  };

  const MAX_NEXT = 4;
  const MAX_NEXT_UPRIGHT = 6;
  const upright = window.matchMedia('(orientation: portrait)');
  const main = document.querySelector('.screen-main');
  const nowSection = document.querySelector('[data-screen-now]');
  const nowList = document.querySelector('[data-screen-now-list]');
  const nextSection = document.querySelector('[data-screen-next]');
  const nextList = document.querySelector('[data-screen-next-list]');
  const done = document.querySelector('[data-screen-done]');

  const pick = (now) => {
    const live = rows.filter((row) => isLive(row, now));
    const most = upright.matches ? MAX_NEXT_UPRIGHT : MAX_NEXT;
    const later = rows.filter((row) => row.startAt > now);
    const upcoming = [];
    // Whole starting times only: a line for one room and none for the room
    // beside it would read as if nothing were on there.
    while (later.length) {
      const together = later.filter((row) => row.startAt === later[0].startAt);
      if (upcoming.length && upcoming.length + together.length > most) break;
      upcoming.push(...together.sort(inOrder));
      later.splice(0, together.length);
    }
    return { live, upcoming };
  };

  const id = (row) => row.start + row.title;
  const signature = ({ live, upcoming }, now) =>
    [dayKey(now), live.map(id).join(','), upcoming.map(id).join(',')].join('|');

  const draw = ({ live, upcoming }, now) => {
    bars = [];
    const sessions = live.filter(isSession).sort(inOrder);
    const everyone = live.filter((row) => !isSession(row));
    // A break takes the place of a room with nothing on. While every room is
    // busy it is left out: the rooms are what people are looking for.
    const shown =
      sessions.length < Math.max(rooms.length, 1) ? [...sessions, ...everyone.slice(0, 1)] : sessions;

    nowList.replaceChildren(...shown.map(nowBlock));
    nowList.classList.toggle('screen-now-list--solo', shown.length === 1);
    nowSection.hidden = !shown.length;
    nextList.replaceChildren(...upcoming.map((row) => nextRow(row, now)));
    nextSection.hidden = !upcoming.length;
    main.classList.toggle('screen-main--quiet', !shown.length);
    done.hidden = shown.length > 0 || upcoming.length > 0;
    bars.forEach((update) => update(now));

    // What is on keeps its size; what follows gives up the lines that do not fit.
    const floor = main.getBoundingClientRect().bottom + 0.5;
    while (nextList.children.length > 1 && nextSection.getBoundingClientRect().bottom > floor) {
      nextList.lastElementChild.remove();
    }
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
    setText(clockText, time(now));
    setText(dayText, dayLabel(now));

    const picked = pick(now);
    const current = signature(picked, now);
    if (current !== drawn) {
      draw(picked, now);
      drawn = current;
    } else {
      bars.forEach((update) => update(now));
    }
    rotate(now);
  };

  tick();
  setInterval(tick, 1000);

  const redraw = () => {
    drawn = null;
  };
  window.addEventListener('resize', redraw);
  // A font that arrives late changes how much fits, each time one does.
  if (document.fonts) {
    document.fonts.ready.then(redraw);
    document.fonts.addEventListener('loadingdone', redraw);
  }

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
