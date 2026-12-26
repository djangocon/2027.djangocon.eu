<picture>
  <source media="(prefers-color-scheme: light)" srcset="djangocon/static/images/logo/logo_djceu27_light.svg">
  <img src="djangocon/static/images/logo/logo_djceu27.svg" height="100" alt="DjangoCon Europe 2027 Innsbruck">
</picture>

🌍 [2027.djangocon.eu](https://2027.djangocon.eu/) \
📍 Innsbruck, Austria \
📅 17–21 February 2027

[![built-with](https://img.shields.io/badge/built%20with-Cookiecutter%20Django-blue.svg)](https://github.com/cookiecutter/cookiecutter-django)
[![code-style](https://img.shields.io/badge/code%20style-ruff-261230.svg)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

## Local development

Requirements: Docker and [just](https://just.systems) (`brew install just`).

```bash
just build   # creates .envs/.django if missing and builds the images
just up      # django on http://localhost:8000, browser-sync on http://localhost:3000
just logs    # follow the logs (or `just logs node`)
just down
```

`just` on its own lists every recipe. The node container watches `djangocon/static/sass`
and recompiles `project.css` on change — edit the SCSS, never the CSS. Other useful
recipes: `just manage <cmd>`, `just shell`, `just lint` (all pre-commit hooks),
`just pytest`, `just assets` (one-off SCSS/JS build), `just collectstatic`,
`just prune-branches` (deletes your local branches that were merged and removed
on GitHub).

The site has no database and no models: every page is rendered from the files in
`djangocon/content/`. There is nothing to migrate.

### The schedule

The programme is managed in [pretalx](https://pretalx.evolutio.pt/djangocon-europe-2027/)
and copied into the repository, never fetched at request time:

```bash
just schedule   # or: python manage.py fetch_schedule
```

Or, without a local checkout: Actions → Schedule → "Run workflow"
(`.github/workflows/schedule.yml`). It runs the same command and opens a PR
that merges itself once CI passes. It needs the `SCHEDULE_BOT_TOKEN` secret, and
"Allow auto-merge" in the repository settings for the merge to be automatic; see
the comment at the top of the workflow. It is manual for now; the cron lines to
run it on a timer are in the file, commented out.

The command writes `djangocon/content/schedule.json`, speaker photos (WebP) under
`static/images/speakers/` and a 1200×630 share card per session under
`static/images/og/talks/`. Review the diff and commit it. Until pretalx publishes
the timetable, only the featured sessions are public, and `/talks/schedule/`
lists them; afterwards it becomes a timetable by day and room, with
`/talks/<code>/` pages, stars ("My schedule", kept in the visitor's browser) and
an `.ics` feed at `/talks/schedule.ics` (`?talks=CODE,CODE` for one person's picks).
The schedule page offers the feed two ways: "Subscribe" (a `webcal://` link, so
the visitor's calendar follows room and time changes) and a one-off download.

Every speaker has a page too, at `/talks/speakers/<name>/`
(`/talks/speakers/ada-lovelace/`), with their bio and sessions; it is in the
sitemap and unfurls with the share card of their first session. The address is
made from the name in pretalx, so it changes if the name does.

Breaks, registration and lightning talks are edited in pretalx as well (as
breaks in its schedule editor) and fetched with the sessions, from the pretalx
REST API's `slots/` endpoint, which needs no token for a published schedule.
What pretalx does not hold, such as the sprints and the party, goes in
`djangocon/content/schedule_extras.json` by hand; the file's first lines explain
the fields. Both show on the timetable across the rooms, and stay there while a
filter is on. The calendar feed carries all of them except the breaks.

During the conference the schedule page opens scrolled to what is on, unless the
link names a day (`#day-thu`) or the visitor came back to the page with Back.

The home page hero changes with the date: countdown before, "on now" during,
recordings and photos after (links in `content/home/hero.md`). With `DEBUG`
on, add `?now=2027-02-18T11:00` to any URL to see it as it will be then.

### The screen at the venue

`/screen/` is a page for a TV: open it full screen (F11, or a browser in kiosk
mode) on whatever drives the display and leave it. It is made to be read in a
glance from across a foyer, so it shows little and shows it large:

- the clock;
- what is on now, one block per room: the room, the title, the speaker, when
  it ends, and a bar that fills as it runs (a break takes the place of a room
  with nothing on);
- what is next, one line each: the time, the title and the room;
- one panel that shows one thing at a time: a QR code to the schedule, the
  Wi-Fi and Code of Conduct contact, each sponsor in turn and, once there is a
  link, a QR code to sign up for a lightning talk.

Session types, abstracts and anything else that would shrink the letters are
left to the schedule page the QR code opens.

A display turned upright gets its own layout without being asked: the same
blocks and lines down the screen, and the panel in a band under them.

Flags in the address change how it behaves: `?room=main-hall` keeps one room,
for a screen at its door, and `?theme=light` suits a bright room (dark is the
default). Move the mouse and an icon appears in the bottom left corner; point
at it for the list of flags, each choice a link that keeps the others. With
`DEBUG` on, the list also offers moments to preview (`?now=`).

- It scales to the display and follows the clock by itself. Every minute it
  asks the site for changes: a schedule update is drawn in place, anything
  else (a deploy) reloads the page. If the network drops it keeps showing
  what it has.
- The lightning talk sign-up link, the Wi-Fi and the Code of Conduct contact
  come from `content/home/companion.md`, the same fields the installed app
  shows. The lightning talk slide appears while a lightning talk slot is still
  to come.
- It is not linked from the site and asks search engines not to index it.
- Its styles and script are their own files (`sass/screen.scss`,
  `js/screen.js`), so the rest of the site does not carry them.

### Without Docker

Python 3.12+ (production runs 3.14) and Node 22 are required (see `pyproject.toml` / `package.json`).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements/local.txt
npm ci && npm run build          # or `npm run dev` to watch SCSS/JS
python manage.py runserver
```

### Code quality

Python is linted and formatted by [ruff](https://docs.astral.sh/ruff/), templates by
[djLint](https://djlint.com/), everything else by prettier — all wired through
pre-commit (`pre-commit install` once, or `just lint` to run everything).

## Deploying

Production settings live in `config/settings/production.py` and are driven by
environment variables: `DJANGO_SECRET_KEY` (required), `DJANGO_ALLOWED_HOSTS`
(default `2027.djangocon.eu`), `DJANGO_SECURE_HSTS_SECONDS`
(default one year), `DJANGO_GA4_MEASUREMENT_ID` (default
`G-C4K64NWHSN`; set it empty to turn analytics off), and optionally
`DJANGO_GIT_COMMIT`, the commit the footer shows as the site's version: it is
read from the checkout's `.git` when that exists, so only a deploy without one
(a container image, an archive) needs to set it. Static files are collected
into `staticfiles/` by `manage.py collectstatic`, with fingerprinted names and
pre-compressed `.gz` copies. WhiteNoise serves them with a one-year cache when
requests reach Django; a front server that serves `/static/` itself has to set
that cache header (fingerprinted names only) and serve the `.gz` copies
(`gzip_static on` in nginx) on its own. Run the app with
gunicorn (`gunicorn config.wsgi`).

## SEO and analytics

`/robots.txt` and `/sitemap.xml` are both generated, not checked in. The sitemap
walks `djangocon/content/` and lists every folder that renders a page, so adding
a page adds a sitemap entry with no extra step — see `djangocon/site/sitemaps.py`.

Google Analytics 4 is **off unless `DJANGO_GA4_MEASUREMENT_ID` is set**, so local
development and CI never send hits — including in Docker, where `.envs/.django`
does not set it. To see the banner locally, run with the variable set:

```bash
docker compose run --rm -e DJANGO_GA4_MEASUREMENT_ID=G-C4K64NWHSN -p 8000:8000 \
  django python manage.py runserver 0.0.0.0:8000
```

Where it is configured, `gtag.js` is still not loaded until the visitor accepts
analytics cookies: nothing is requested from Google and no cookie is written
before that. The choice is kept in `localStorage` under `cookie-consent`. This is
what the [privacy guide](djangocon/content/conduct/privacy_guide/cookies.md)
promises, so keep the two in step if you change the behaviour.

The tag is split in two, following Google's gtag.js install guide:
`modules/analytics_head.html` sets up the consent gate in `<head>` (so a returning
visitor who already accepted starts measuring immediately) and
`modules/analytics_banner.html` carries the banner markup at the end of `<body>`.
There is no `<noscript>` fallback: that belongs to Google Tag Manager, whose
noscript iframe still fires tags without JavaScript. GA4 measures purely in JS, so
a `<noscript>` block could not report anything.

## Editing site content

No Python needed for any of this. The footer of every page has an "edit this
page" link to its text on GitHub: the Markdown file when the page is one file,
its folder when it is several sections. (A talk or a speaker page links to its
template instead: their words come from pretalx and are edited there.)

**Page text** lives in `djangocon/content/<section>/<page>/*.md`. Each file starts
with a small metadata block between two `---` lines:

```
---
title: How to Apply
layout: simple
order: 1
---
```

It looks like YAML front matter but is read as plain `key: value` lines: write
the value as it should appear, without quotes, even when it has a colon in it.

`order` sets the position on the page, and `layout` picks a template from
`djangocon/templates/modules/`. A layout name that doesn't exist falls back to
`simple` rather than breaking the page. Adding a `.md` file to a folder adds a
section to that page. Use `##`/`###` headings inside the body — the page title is
the only `<h1>`. Add `published: false` to park a section without deleting it.

The text search engines show under the page title comes from the page's first
paragraph that is at least 50 characters long. To write it yourself, add
`description:` (160 characters at most) to the metadata of the page's first
file.

**The edition's facts** (name, site address, dates, venue, ticket link and the
ticket cards with their prices) live in `djangocon/content/event.json`. Page
titles, share tags, the schema.org markup, the calendar feed, `llms.txt`, the
countdown and the conference-week home page all read them from there. Text
written in the Markdown pages does not: when a fact changes, search
`djangocon/content/` for the old value too.

Some layouts carry their own copy in the template rather than in the `.md`
(`home_about`, `home_dates`, `past_edition`, `credits`); edit
those under `djangocon/templates/modules/`.

**Images** go under `djangocon/static/images/` and are referenced as
`/static/images/...` (the path is rewritten to the cached, fingerprinted URL
when the page renders). Keep each file under 300 KB, or the test suite fails.
For photos that usually means:

- save as WebP (or JPEG), never PNG;
- size it for where it is shown, at twice the displayed width at most. A photo
  shown in a 400px column needs to be 800px wide, not 4000px. Offer a smaller
  copy through `srcset` when it also shows on phones (see
  `content/home/past_edition.md` for an example);
- give the `<img>` its `width`, `height` and, when it is not at the top of the
  page, `loading="lazy"`.

[Squoosh](https://squoosh.app/) does the resizing and conversion in the
browser, or `cwebp -q 78 -resize 800 0 in.png -o out.webp` from the command
line.

**The T-shirt design** goes in `djangocon/static/images/tshirt/` as `front.svg`
(or `.png`, `.webp`) and, if the back is printed, `back.svg`. As soon as there is
a front print, `/information/tshirts/` shows it on a dark 3D shirt the visitor can
turn; until then the page is only its text. The print needs a transparent
background and light ink, and fills an area 5 wide by 6 high, from the top
(1200×1440 for a PNG or WebP). Convert the text of an SVG to outlines: it cannot
load the site's fonts. Say what the prints show with `front:` and `back:` in the
page's metadata, for people who cannot see them. To work on the viewer before
there is a design, open the page locally with `?sample`.

**Sponsors** live in `djangocon/content/sponsors.json`, grouped by tier. Copy an
existing entry to add one. Empty tiers are hidden automatically. Set `filter` to
`true` when a dark logo needs inverting to white. On the sponsors page, Gold and
above get larger cards and logos, and a `description` opens from an "About" link
under the logo.

**The menu** lives in `djangocon/content/navigation.json`. Submenu URLs must match
a folder under `content/` and end with a trailing slash. To hide an item without
deleting it, move it into the `_disabled` block.

## Code of Conduct

As a contributor, you can help us keep the Django community open and inclusive.
Please read and follow our [Code of Conduct](CODE_OF_CONDUCT.md).

## Getting Started

Get started contributing by reading our [Contributing](CONTRIBUTING.md) guidelines.

## How to Contribute to DjangoConEu website

To contribute to this project, please follow these steps:

1. Fork the Repo
2. Clone the Repo to your local machine
3. Follow "Local Development"
4. make changes and submit a PR( we will review)

## Built With

- [Python](https://docs.python.org/3/) - Programming language
- [Django](https://docs.djangoproject.com/) - Web framework

## License

This project is licensed under the MIT License - see the [LICENSE.md](LICENSE.md) file for details.
