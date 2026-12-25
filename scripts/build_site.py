#!/usr/bin/env python3
"""Build the moosewear daily-fit calendar site from the ledger.

Reads the wearer's SQLite ledger (default: wardrobe.db in the repo
root), the per-day images in images/ (named YYYY-MM-DD.webp), and
the art sidecars in art/ (one JSON per artwork: the day's hero
portrait and any later pieces, written by `wardrobe art record`),
and writes a static site to _site/:

  index.html        Home: the latest day's hero, then its fit, compact
  calendar.html     the latest month's calendar, and every month
  specials.html     the shelf: every special page, collected
  about.html        who Moose is, what lives here, how it is made
  <YYYY-MM>.html    one calendar page per month with fits
  day/<date>.html   one page per fit: big image, weather, outfit, why
  fits.json         the raw data, for anything that wants it
  assets/           site/style.css and site/site.js, copied through
  images/           copied through

Standard library only. Run by .github/workflows/pages.yml on every
push to main, and by hand with:

  python3 scripts/build_site.py [LEDGER] [OUT]
"""

import calendar
import hashlib
import html
import json
import re
import shutil
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "images"
ART = ROOT / "art"
ASSETS = ROOT / "site"
REPO_URL = "https://github.com/rastreus/moosewear"
FONTS = ("https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght,SOFT,WONK"
         "@9..144,400..900,0..100,0..1&family=Nunito:wght@400..800&display=swap")


def esc(s):
    return html.escape(str(s), quote=True)


# ---------- weather ----------

# First match wins, so the most dramatic weather in a mixed forecast
# ("AM rain showers then mostly cloudy") sets the day's sky.
SKIES = [
    ("storm", r"thunder|storm|lightning"),
    ("snow", r"snow|sleet|flurr|blizzard|ice"),
    ("rain", r"rain|shower|drizzle|sprinkle"),
    ("fog", r"fog|mist|haze|smoke"),
    ("partly", r"(?=.*(sun|clear|fair))(?=.*(cloud|overcast))|partly"),
    ("cloudy", r"cloud|overcast|gr[ae]y"),
    ("sunny", r"sun|clear|fair|bright"),
]


def sky_of(condition):
    text = condition.lower()
    for kind, pattern in SKIES:
        if re.search(pattern, text):
            return kind
    return "cloudy"


_SUN = ('<circle cx="{x}" cy="{y}" r="{r}" fill="#ffc93c" stroke="#e39b0b" '
        'stroke-width="1.5"/>')
_RAYS = ('<g stroke="#e39b0b" stroke-width="2" stroke-linecap="round">'
         '<path d="M16 3v3M16 26v3M3 16h3M26 16h3M6.8 6.8l2.1 2.1M23.1 23.1'
         'l2.1 2.1M6.8 25.2l2.1-2.1M23.1 8.9l2.1-2.1"/></g>')
_CLOUD = ('<path d="M9.5 {b}h13a5 5 0 0 0 .9-9.92 7 7 0 0 0-13.5 1.3A4.3 4.3 0 0 0 '
          '9.5 {b}z" fill="#fff" stroke="#9089a8" stroke-width="1.6" '
          'stroke-linejoin="round" transform="translate({dx} 0)"/>')

ICONS = {
    "sunny": _RAYS + _SUN.format(x=16, y=16, r=6),
    "partly": ('<g transform="translate(-4 -4) scale(.8)">' + _RAYS
               + _SUN.format(x=16, y=16, r=6) + "</g>"
               + _CLOUD.format(b=27, dx=2)),
    "cloudy": (_CLOUD.format(b=20, dx=-3).replace('fill="#fff"', 'fill="#e6e3ef"')
               + _CLOUD.format(b=26, dx=2)),
    "rain": (_CLOUD.format(b=19, dx=0)
             + '<g stroke="#4f97d1" stroke-width="2" stroke-linecap="round">'
             '<path d="M11 23l-1.5 4M16.5 23 15 27M22 23l-1.5 4"/></g>'),
    "storm": (_CLOUD.format(b=18, dx=0)
              + '<path d="M17.5 19 13 25h4l-2 5 6-7.5h-4l2-3.5z" fill="#ffc93c" '
              'stroke="#e39b0b" stroke-width="1.2" stroke-linejoin="round"/>'),
    "snow": (_CLOUD.format(b=19, dx=0)
             + '<g fill="#8ec1e6"><circle cx="10.5" cy="24.5" r="1.6"/>'
             '<circle cx="16" cy="27.5" r="1.6"/><circle cx="21.5" cy="24.5" r="1.6"/></g>'),
    "fog": ('<g stroke="#a09bb3" stroke-width="2.4" stroke-linecap="round">'
            '<path d="M5 11h17M9 16h18M5 21h15M11 26h14"/></g>'),
}


def icon(kind, cls="wx-icon"):
    return (f'<svg class="{cls}" viewBox="0 0 32 32" aria-hidden="true" '
            f'focusable="false">{ICONS[kind]}</svg>')


HANGER = ('<svg class="{cls}" viewBox="0 0 64 64" fill="none" stroke="currentColor" '
          'stroke-width="4" stroke-linecap="round" stroke-linejoin="round" '
          'aria-hidden="true"><path d="M26 13a6 6 0 1 1 6 6v4"/><path d="M32 23 '
          '7 42.5c-2 1.6-.9 4.5 1.6 4.5h46.8c2.5 0 3.6-2.9 1.6-4.5L32 23z"/></svg>')

FAVICON = ("data:image/svg+xml," + HANGER.format(cls="f")
           .replace('stroke="currentColor"', 'stroke="%23c8601d"')
           .replace('class="f"', 'xmlns="http://www.w3.org/2000/svg"')
           .replace('"', "'").replace("<", "%3C").replace(">", "%3E"))


def decor(kind):
    """Weather drawn behind the big photo: sun, clouds, rain, snow."""
    def puff(top, left, width, delay=0):
        return (f'<svg class="puff" viewBox="0 0 32 32" style="top:{top}%;'
                f'left:{left}%;width:{width}%;animation-delay:-{delay}s">'
                + _CLOUD.format(b=24, dx=0) + "</svg>")

    def falls(n, seed):
        out = []
        for i in range(n):
            x = (i * 37 + seed) % 96 + 2
            out.append(f'<span class="fall" style="--x:{x}%;'
                       f'--d:-{(i * 0.53) % 3:.2f}s;--t:{1.3 + (i % 4) * 0.25:.2f}s;'
                       f'--y:{(i * 23) % 80 + 5}%"></span>')
        return "".join(out)

    sun = '<svg class="orb" viewBox="0 0 32 32">' + ICONS["sunny"] + "</svg>"
    parts = {
        "sunny": sun,
        # Kept to the corners, clear of the wearer's head.
        "partly": sun + puff(15, 70, 24),
        "cloudy": puff(4, 3, 22) + puff(10, 74, 23, 6) + puff(48, 82, 15, 3),
        "rain": puff(3, 3, 22) + puff(7, 74, 23, 5) + falls(12, 5),
        "storm": puff(3, 3, 23) + puff(6, 73, 24, 5) + falls(14, 11),
        "snow": puff(4, 74, 22) + falls(14, 3),
        "fog": "".join(f'<span class="mist" style="top:{t}%;left:{l}%;'
                       f'animation-delay:-{d}s"></span>'
                       for t, l, d in ((20, -20, 0), (46, 30, 4), (70, -10, 8))),
    }
    return f'<span class="decor" aria-hidden="true">{parts[kind]}</span>'


def raindrop(pct, day):
    """A droplet filled to the chance of precipitation; `day` keys its clipPath."""
    pct = max(0, min(100, int(pct)))
    top = 2 + 26 * (1 - pct / 100)
    path = "M13 2C9 8 4 13.5 4 19a9 9 0 0 0 18 0C22 13.5 17 8 13 2z"
    clip = f"drop-{day}"
    return (f'<svg class="drop" viewBox="0 0 26 30" aria-hidden="true">'
            f'<clipPath id="{clip}"><path d="{path}"/></clipPath>'
            f'<rect x="0" y="{top:.1f}" width="26" height="30" fill="#6aa9dc" '
            f'clip-path="url(#{clip})"/>'
            f'<path d="{path}" fill="none" stroke="#4f97d1" stroke-width="1.8"/></svg>')


# ---------- the outfit's palette ----------

COLORS = {
    "white": "#f7f5ef", "ivory": "#f6f0dc", "cream": "#f2e6c9", "bone": "#e9e0cc",
    "ecru": "#e3d6b8", "oat": "#dccdb0", "oatmeal": "#d8c8a8", "beige": "#d8c3a0",
    "sand": "#d6bf94", "khaki": "#bfae7d", "tan": "#c39a6b", "camel": "#c08a4b",
    "fawn": "#c8a27a", "taupe": "#8f7d6e", "caramel": "#b8732f", "cognac": "#9a4e1e",
    "chestnut": "#8a4a26", "chocolate": "#5c3520", "cocoa": "#6b4532",
    "mocha": "#7a5541", "espresso": "#3f2a20", "brown": "#7a4d2b",
    "black": "#26221f", "charcoal": "#45434a", "slate": "#5f6b78", "ash": "#a4a09a",
    "grey": "#9a9895", "gray": "#9a9895", "heather-grey": "#a9a6a3",
    "dove-grey": "#bdbab6", "silver": "#c5c8cc", "pewter": "#8f9396",
    "red": "#c8352e", "cherry": "#b8202b", "cherry-red": "#c0232c",
    "scarlet": "#d12b23", "crimson": "#a8172e", "tomato": "#e0533b",
    "brick": "#a5432f", "rust": "#b4532a", "rust-red": "#a9432a",
    "rust-orange": "#c0602a", "terracotta": "#c4643f", "burgundy": "#7b1e34",
    "maroon": "#6d1f2a", "wine": "#6e2338", "oxblood": "#5e1a1d",
    "ruby": "#a51d3f", "raspberry": "#c22e5d", "berry": "#8e2c56",
    "pink": "#eea3b6", "blush": "#f0bfb8", "rose": "#d9798a", "dusty-rose": "#c98f93",
    "coral": "#ee7b62", "salmon": "#f09a82", "peach": "#f6b98f", "apricot": "#f3a86b",
    "fuchsia": "#c2358f", "magenta": "#b5307f",
    "orange": "#ea7a26", "burnt-orange": "#c35a1c", "pumpkin": "#df6f1f",
    "amber": "#e39a2c", "marigold": "#efa52c", "saffron": "#f0a91f",
    "tangerine": "#f2862b", "ochre": "#c98d2e", "mustard": "#d4a42a",
    "gold": "#d6aa3a", "golden": "#d9a93b", "honey": "#d9a441", "butter": "#f6e08f",
    "buttercup": "#f4cf45", "buttercup-yellow": "#f2c94c", "yellow": "#f3cd3c",
    "lemon": "#f5e161", "lime": "#a8c94a", "chartreuse": "#b5c43a",
    "green": "#4b8b4e", "olive": "#6f7139", "moss": "#6c7a3c", "sage": "#a3b18f",
    "mint": "#a9dbc0", "seafoam": "#93cdb6", "jade": "#3f9b78", "emerald": "#2b8a5c",
    "pine": "#2f5a40", "forest": "#2f5233", "forest-green": "#2f5a35",
    "hunter-green": "#2e4d34",
    "teal": "#2f7f82", "deep-teal": "#1f5f66", "turquoise": "#3fb6b0",
    "aqua": "#66c9cf", "blue": "#3b6fb6", "sky-blue": "#89bde6",
    "cornflower": "#6b8fd6", "cobalt": "#2c4fa8", "denim": "#4f6d93",
    "indigo": "#3a3d7c", "navy": "#253457", "periwinkle": "#9aa3e0",
    "purple": "#7b4a9b", "violet": "#7f5ab3", "plum": "#6e3b5f",
    "dusty-plum": "#8a5d7c", "mauve": "#b08497", "lilac": "#c3a9d6",
    "lavender": "#b9a7d8",
}

_WORD = re.compile(r"[a-z]+(?:-[a-z]+)*")


def palette(outfit, limit=8):
    """Named colors in the outfit, in order of appearance."""
    found = []
    for word in _WORD.findall(outfit.lower()):
        names = [word] if word in COLORS else [p for p in word.split("-") if p in COLORS]
        for name in names:
            if COLORS[name] not in (c for _, c in found):
                found.append((name.replace("-", " "), COLORS[name]))
    return found[:limit]


def buttons(outfit):
    """Felt dots for the outfit's colors; the names live in the
    outfit text itself, so a printed label would only restate it."""
    items = "".join(
        f'<li title="{esc(name)}"><span class="button" style="--c:{hexc}"></span></li>'
        for name, hexc in palette(outfit))
    if not items:
        return ""
    return f'<ul class="buttons" aria-label="The palette">{items}</ul>'


# ---------- dates ----------

def d_of(f):
    return date.fromisoformat(f["date"])


def long_date(d):
    return f"{d:%A}, {d:%B} {d.day}"


def short_date(d):
    return f"{d:%a}, {d:%b} {d.day}"


def streak(fits):
    """Consecutive days ending on the latest fit."""
    days = {d_of(f) for f in fits}
    day, n = max(days), 0
    while day in days:
        n += 1
        day -= timedelta(days=1)
    return n


# ---------- components ----------

def photo(f, root, *, lazy=True, with_decor=False):
    kind = sky_of(f["condition"])
    if f["has_image"]:
        loading = ' loading="lazy"' if lazy else ' fetchpriority="high"'
        inner = (f'<img src="{root}images/{f["date"]}.webp" width="1600" '
                 f'height="1600" alt="{esc(f["outfit"])}"{loading} decoding="async">')
    else:
        inner = (f'<span class="no-photo" role="img" aria-label="No photo for '
                 f'this day">{HANGER.format(cls="")}</span>')
    return kind, (decor(kind) if with_decor else "") + inner


def weather(f):
    """One line: condition, the day's range, the rain chance.

    No Sky/Temp/Rain labels — the icon, the °F, and the droplet
    already say which is which (clean-copy rung 2), and the
    gradient thermometer bar was decoration, not information.
    """
    kind = sky_of(f["condition"])
    return f"""<p class="wx">
  <span class="wx-cond">{icon(kind)}<span>{esc(f['condition'])}</span></span>
  <span class="wx-temps">{f['low_f']}°–{f['high_f']}°F</span>
  <span class="wx-rain">{raindrop(f['precip_pct'], f['date'])}<span>{f['precip_pct']}% rain</span></span>
</p>"""


def feature(f, root, *, on_day=False):
    kind, pic = photo(f, root, lazy=False, with_decor=True)
    d = d_of(f)
    if on_day:
        sky = f'<div class="sky sky-{kind}">{pic}</div>'
        top = ""
    else:
        sky = (f'<a class="sky sky-{kind}" href="{root}day/{f["date"]}.html" '
               f'aria-label="Open {long_date(d)}">{pic}</a>')
        top = (f'<p class="eyebrow"><span data-latest="{f["date"]}">Latest fit</span>'
               f' · {long_date(d)}</p>')
    return f"""<section class="feature{' on-day' if on_day else ''}">
  {sky}
  <div class="feature-body">
    {top}
    <p class="fit-text">{esc(f['outfit'])}</p>
    {buttons(f['outfit'])}
    {weather(f)}
    <aside class="why" aria-label="Why this fit"><p>{esc(f['reason'])}</p></aside>
  </div>
</section>"""


def calendar_grid(y, m, by_day, root):
    cells = []
    for d in calendar.Calendar(firstweekday=6).itermonthdates(y, m):
        if d.month != m:
            cells.append('<li class="cal-day is-blank" aria-hidden="true"></li>')
            continue
        f = by_day.get(d.day)
        if not f:
            cells.append(f'<li class="cal-day" data-date="{d}">'
                         f'<span class="num">{d.day}</span></li>')
            continue
        kind, pic = photo(f, root)
        label = f"{long_date(d)}: {f['condition']}, {f['high_f']}° / {f['low_f']}°"
        cells.append(
            f'<li class="cal-day has-fit" data-date="{d}"><a href="{root}day/{d}.html" '
            f'aria-label="{esc(label)}"><span class="sky sky-{kind}">{pic}</span>'
            f'<span class="num">{d.day}</span>{icon(kind, "mini")}'
            f'<span class="hi">{f["high_f"]}°</span></a></li>')
    heads = "".join(f'<span><span class="long">{n}</span><span class="short">{n[0]}'
                    f"</span></span>"
                    for n in ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"))
    return (f'<div class="cal-weekdays" aria-hidden="true">{heads}</div>'
            f'<ol class="cal" role="list">{"".join(cells)}</ol>')


def tabs(root, current):
    """The site's tabbed navigation, on every page.

    Home is the front door; Calendar is the months; Specials is
    the shelf where one-off pages collect; About is who Moose is.
    GitHub rides along as a plain link — the source lives there,
    not here.
    """
    def tab(key, href, label):
        if key == current:
            return (f'<a class="tab is-active" href="{root}{href}" '
                    f'aria-current="page">{label}</a>')
        return f'<a class="tab" href="{root}{href}">{label}</a>'

    return f"""<nav class="tabs" aria-label="Site">
  {tab("home", "index.html", "Home")}
  {tab("calendar", "calendar.html", "Calendar")}
  {tab("specials", "specials.html", "Specials")}
  {tab("about", "about.html", "About")}
  <a class="tab tab-gh" href="{REPO_URL}">GitHub</a>
</nav>"""


def feature_compact(f, root):
    """Today's fit, small: a thumbnail, the outfit, the weather.

    The front page belongs to the hero; the fit rides beneath it
    at rail height and links to its day page, where the full
    feature — palette, reason, timeline — still lives.
    """
    kind, pic = photo(f, root)
    d = d_of(f)
    return f"""<section class="feature-compact" aria-label="Today’s fit">
  <a class="sky sky-{kind}" href="{root}day/{f['date']}.html" aria-label="Open {long_date(d)}">{pic}</a>
  <div class="fc-body">
    <p class="eyebrow"><span data-latest="{f['date']}">Latest fit</span> · {long_date(d)}</p>
    <p class="fit-text">{esc(f['outfit'])}</p>
    {weather(f)}
  </div>
</section>"""


def footer(root):
    return f"""<footer class="foot">
  <p><a href="{root}fits.json">fits.json</a> · <a href="{REPO_URL}">GitHub</a></p>
</footer>"""


def layout(title, body, root, *, description, body_class=""):
    css_v = _version(ASSETS / "style.css")
    js_v = _version(ASSETS / "site.js")
    hanger_mask = FAVICON.replace("%23c8601d", "black")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="theme-color" content="#fbf5ea" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#1e1923" media="(prefers-color-scheme: dark)">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<link rel="icon" href="{FAVICON}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{esc(FONTS)}">
<link rel="stylesheet" href="{root}assets/style.css?v={css_v}">
<style>:root{{--hanger:url("{hanger_mask}")}}.sr-only{{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}}</style>
<script src="{root}assets/site.js?v={js_v}" defer></script>
</head>
<body class="{body_class}">
<div class="wrap">
{body}
{footer(root)}
</div>
</body>
</html>
"""


def _version(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def brand(root, small=False):
    cls = "brand brand-small" if small else "brand"
    return (f'<a class="{cls}" href="{root}index.html">{HANGER.format(cls="brand-mark")}'
            f'<span class="brand-name">moosewear</span></a>')


def masthead(fits, root):
    """Brand at display size; the record as one small line.

    The tagline and the footer used to restate what the stats
    already prove (dressed for the weather, never repeats) —
    one statement of an idea per page, and it is this line.
    """
    n, run = len(fits), streak(fits)
    where = fits[-1]["location"]
    plural = "" if n == 1 else "s"
    return f"""<header class="masthead">
  {brand(root)}
  <p class="stats"><b>{n}</b> fit{plural} · <b>0</b> repeats · <b>{run}</b>-day streak · {esc(where)}</p>
</header>"""


# ---------- Specials: one-off pages, collected on a shelf ----------

# A special is data, not a code path. Each entry carries everything
# the shared machinery needs — the banner on its day and on Home,
# and its card on the Specials shelf — while its page itself stays
# bespoke code (everhalls_page, aqua_page below): each special is
# its own little world, with its own accent tokens in the CSS,
# keyed by "prefix" (eh, aqua). A new special is one entry here,
# one page function, and its world's CSS. Registry order is
# creation order: entry N is "Special No. N" on the shelf.
SPECIALS = [
    {
        "slug": "everhalls",
        "page": "everhalls.html",
        "prefix": "eh",
        "date": "2026-12-01",
        "title": "The Everhalls",
        "blurb": ("Four landscapes after GLUMLOT’s liminal weirdcore "
                  "video. Moose is in every scene — small, and not "
                  "the subject."),
        "cta": "Enter the Everhalls",
        "card_image": "2026-12-01-everhalls-1.webp",
        "card_alt": ("The giant pink head and its tongue-slide, "
                     "with Moose tiny on it"),
        "source": ("https://x.com/glumlot_/status/2127133117890912366"
                   "?a=6tHusu2-4QT-8CkLpI8&s=46"),
        "outfit": (
            "A lavender patchwork fleece vest — warped checkerboard on one "
            "side, mustard plaid with moon and cloud patches on the other — "
            "over a cream waffle top, a dusty-pink fuzzy scarf, grey baggy "
            "pants with a plaid star patch, moon-and-star socks, brown boots."),
        "scenes": [
            ("2026-12-01-everhalls-1.webp", "Arrival",
             "Down the tongue-slide of the giant pink head, into the pool "
             "garden, under a starfield disc in a daytime sky."),
            ("2026-12-01-everhalls-2.webp", "Audience",
             "Among the white birches and orange ceiling discs, the "
             "star-creature rises dripping over the maze pool. Moose is on "
             "the steps at the right edge, looking up."),
            ("2026-12-01-everhalls-3.webp", "The Touch",
             "In the pink-tiled corridor the halo comes apart overhead like "
             "torn fabric, stars spilling through. The creature floats "
             "toward the light; Moose is small on the tiles, hand raised."),
            ("2026-12-01-everhalls-4.webp", "Departure",
             "It takes the wizard, not Moose. From a black glossy shore, "
             "tiny and left behind, he watches them reach the floating "
             "disc-world among the ringed planets."),
        ],
    },
    {
        "slug": "aqua-splash",
        "page": "aqua-splash.html",
        "prefix": "aqua",
        "date": "2026-12-01",
        "title": "Aqua Splash",
        "blurb": ("A tribute to Pantone’s Color of the Year 2027 — a "
                  "pearl-holographic Miami dreamscape, with Moose "
                  "small inside it."),
        "cta": "Step into the water",
        "card_image": "2026-12-01-aqua-splash-1.webp",
        "card_alt": ("An endless aqua pool between pearl deco towers, "
                     "Moose small at the railing"),
        "source": ("https://www.pantone.com/color-of-the-year/2027"
                   "?utm_campaign=535956696-COY2027&utm_source=twitter"
                   "&utm_medium=social&utm_content=global_launch"),
        "scenes": [
            ("2026-12-01-aqua-splash-1.webp", "The Long Pool",
             "An aqua canal that is also a pool, running between pearl "
             "deco towers to a vanishing point. Pearl spheres for buoys, "
             "a holographic rainbow, and Moose at the left railing with "
             "a cafecito, watching the water."),
            ("2026-12-01-aqua-splash-2.webp", "The Flooded Lobby",
             "The tide came into the grand lobby and nobody minded. "
             "Mirror-still water, a pearl escalator, flamingos among the "
             "columns — and Moose wading through with his sandals in "
             "his hand, mid-errand."),
        ],
    },
    {
        "slug": "unmaking",
        "page": "unmaking.html",
        "prefix": "um",
        "date": "2026-12-03",
        "title": "Unmaking",
        "blurb": ("Four landscapes after GLUMLOT’s second liminal "
                  "weirdcore video — a tiled room, a patient, and one "
                  "decision. Moose is in every scene, small."),
        "cta": "Enter the Unmaking",
        "card_image": "2026-12-03-unmaking-1.webp",
        "card_alt": ("Her head set on the red crab body under the lit "
                     "halo of bulbs, Moose tiny on the tiles"),
        "source": ("https://x.com/glumlot_/status/2125688897938051220"
                   "?a=zMcvmK_W_HR04qtst5w&s=20"),
        "outfit": (
            "The Everhalls outfit, worn again: a lavender patchwork "
            "fleece vest — warped checkerboard on one side, mustard "
            "plaid with moon and cloud patches on the other — over a "
            "cream waffle top, a dusty-pink fuzzy scarf, grey baggy "
            "pants with a plaid star patch, moon-and-star socks, "
            "brown boots."),
        "scenes": [
            ("2026-12-03-unmaking-1.webp", "Assembly",
             "The red crab claws have set her head on the body, under "
             "the ring of orange bulbs, and the bulbs are lit. She is "
             "made, so the work can begin. Moose is small on the "
             "tiles at the left."),
            ("2026-12-03-unmaking-2.webp", "Transfer",
             "The hanging spider-head apparatus carries the patient "
             "out of the bed and across the room toward the little "
             "red car. He does not walk. Moose is small beside the "
             "bed."),
            ("2026-12-03-unmaking-3.webp", "The Decision",
             "Two heads face each other across the blue tile — hers "
             "against the lit halo, his pale, with the faintest "
             "smile forming. The exchange below is the whole of it. "
             "Moose is small on the floor between them."),
            ("2026-12-03-unmaking-4.webp", "Ascent",
             "The white slide winds up through the starfield, past "
             "the ringed planets, and the red car climbs it straight "
             "into the burning sun. Moose is small on the tile "
             "platform at the bottom, watching."),
        ],
    },
    {
        "slug": "between-stations",
        "page": "between-stations.html",
        "prefix": "st",
        "date": "2026-12-15",
        "title": "Between Stations",
        "blurb": ("A canvas with a dial it keeps turning — order "
                  "when it finds a station, static when it doesn't. "
                  "It never repeats, and it never finishes."),
        "cta": "Drift between stations",
        "card_image": "2026-12-15-between-stations-1.webp",
        "card_alt": ("Long ribbon trails and words that mostly read, "
                     "over a dark violet field, the lattice holding "
                     "square"),
        "source": ("https://github.com/rastreus/moosewear/blob/main"
                   "/site/stations.js"),
        "scenes": [
            ("2026-12-15-between-stations-1.webp", "Lock",
             "The lattice holds its angle, the ribbons run long, "
             "and most of the words read. It will not last."),
            ("2026-12-15-between-stations-2.webp", "Static",
             "Nothing agrees: the hues scatter, the words come "
             "apart into letters, the grid slips its angle. "
             "Still one picture."),
            ("2026-12-15-between-stations-3.webp", "Retune",
             "On the way to somewhere else — the last station's "
             "trails fading under the next one's light."),
        ],
    },
    {
        "slug": "settling-grain",
        "page": "settling-grain.html",
        "prefix": "gr",
        "date": "2026-12-17",
        "title": "Settling Grain",
        "blurb": "Two shapes in a window. One bit.",
        "cta": "Watch it settle",
        "card_image": "2026-12-17-settling-grain-1.webp",
        "card_alt": ("Two black shapes — a soft square and a dome "
                     "with an antenna — on a line in a tall white "
                     "window, in big black-and-white pixels"),
        "source": "https://github.com/77smith-norm/lid",
        "scenes": [
            ("2026-12-17-settling-grain-1.webp", "Settled",
             "Two signs in the light."),
            ("2026-12-17-settling-grain-2.webp", "Settling",
             "Still arriving."),
        ],
    },
    {
        "slug": "bells-in-the-meadow",
        "page": "bells-in-the-meadow.html",
        "prefix": "bm",
        "date": "2026-12-25",
        "title": "The Bells in the Meadow",
        "blurb": ("A Christmas special. This morning's hero found "
                  "the meadow where the wall stood; for Christmas "
                  "the meadow gets a tree — bells, a table, and "
                  "one star. Moose is in every scene, small."),
        "cta": "Walk into the meadow",
        "card_image": "2026-12-25-bells-in-the-meadow-1.webp",
        "card_alt": ("A tall fir tree hung with gold bells and "
                     "paper stars in a wet meadow, Moose tiny "
                     "beside it hanging a bell"),
        "source": "https://rastreus.github.io/moosewear/day/2026-12-25.html",
        "outfit": (
            "A deep holly-green hooded waterproof quilted parka "
            "with brass Christmas bell buttons over a "
            "scarlet-and-cream fair-isle merino sweater with tiny "
            "gold stars and a warm ivory waffle-knit thermal, deep "
            "burgundy fleece-lined wide-wale corduroy trousers, "
            "glossy gold rubber rain boots with cream wool socks "
            "patterned with tiny Christmas trees, a "
            "cranberry-and-gold plaid cashmere scarf with tiny "
            "embroidered holly leaves, forest-green knit gloves, "
            "and a small chestnut canvas satchel with a brass "
            "star charm."),
        "scenes": [
            ("2026-12-25-bells-in-the-meadow-1.webp", "The Raising",
             "Morning. The tree goes up where the wall stood — "
             "bells and paper stars in its branches, a ladder in "
             "the wet grass, a basket of bells still to hang. "
             "Moose hangs the last one he can reach."),
            ("2026-12-25-bells-in-the-meadow-2.webp", "The Table",
             "Noon, and the sky is clearing. A long table under "
             "the tree, candles in glass jars, the dishes still "
             "steaming. The chairs are waiting for whoever "
             "comes."),
            ("2026-12-25-bells-in-the-meadow-3.webp", "The Star",
             "Dusk. One star over the tree, every lantern lit, "
             "and the meadow holding its lights twice — once in "
             "the branches, once in the water."),
        ],
    },
]

for _sp in SPECIALS:
    _sp["files"] = [f for f, _, _ in _sp["scenes"]]
    if _sp.get("outfit"):
        _sp["files"].append(f"{_sp['date']}-{_sp['slug']}-outfit.webp")
SPECIALS_BY_SLUG = {sp["slug"]: sp for sp in SPECIALS}

# Aliases for the two originals (older tests and notes use these).
EVERHALLS_DATE = SPECIALS_BY_SLUG["everhalls"]["date"]
EVERHALLS_SOURCE = SPECIALS_BY_SLUG["everhalls"]["source"]
EVERHALLS_OUTFIT = SPECIALS_BY_SLUG["everhalls"]["outfit"]
EVERHALLS_SCENES = SPECIALS_BY_SLUG["everhalls"]["scenes"]
EVERHALLS_FILES = SPECIALS_BY_SLUG["everhalls"]["files"]
AQUA_DATE = SPECIALS_BY_SLUG["aqua-splash"]["date"]
AQUA_SOURCE = SPECIALS_BY_SLUG["aqua-splash"]["source"]
AQUA_SCENES = SPECIALS_BY_SLUG["aqua-splash"]["scenes"]
AQUA_FILES = SPECIALS_BY_SLUG["aqua-splash"]["files"]
UNMAKING_DATE = SPECIALS_BY_SLUG["unmaking"]["date"]
UNMAKING_SOURCE = SPECIALS_BY_SLUG["unmaking"]["source"]
UNMAKING_OUTFIT = SPECIALS_BY_SLUG["unmaking"]["outfit"]
UNMAKING_SCENES = SPECIALS_BY_SLUG["unmaking"]["scenes"]
UNMAKING_FILES = SPECIALS_BY_SLUG["unmaking"]["files"]
STATIONS_DATE = SPECIALS_BY_SLUG["between-stations"]["date"]
STATIONS_SOURCE = SPECIALS_BY_SLUG["between-stations"]["source"]
STATIONS_SCENES = SPECIALS_BY_SLUG["between-stations"]["scenes"]
STATIONS_FILES = SPECIALS_BY_SLUG["between-stations"]["files"]
GRAIN_DATE = SPECIALS_BY_SLUG["settling-grain"]["date"]
GRAIN_SOURCE = SPECIALS_BY_SLUG["settling-grain"]["source"]
GRAIN_SCENES = SPECIALS_BY_SLUG["settling-grain"]["scenes"]
GRAIN_FILES = SPECIALS_BY_SLUG["settling-grain"]["files"]
GRAIN_SCORE = ("https://github.com/rastreus/moosewear/blob/main"
               "/site/grain.js")


def special_live(sp, images):
    """A special exists only when every one of its images does."""
    return all((images / name).is_file() for name in sp["files"])


def special_banner(f, root):
    """The link into each of the day's special pages, on its day
    and on Home. One banner per live special in the registry,
    dressed in that special's own CSS world (its prefix)."""
    out = []
    for sp in f.get("specials") or []:
        p = sp["prefix"]
        out.append(f"""<section class="{p}-banner" aria-labelledby="{p}-banner-title">
  <a class="{p}-banner-media" href="{root}{sp['page']}">
    <img src="{root}images/{sp['card_image']}" width="1600" height="900"
         alt="{esc(sp['card_alt'])}"
         loading="lazy" decoding="async">
  </a>
  <div class="{p}-banner-body">
    <p class="eyebrow">Special · {long_date(d_of(f))}</p>
    <h2 class="section-title" id="{p}-banner-title">{esc(sp['title'])}</h2>
    <p>{esc(sp['blurb'])}</p>
    <p><a class="{p}-banner-link" href="{root}{sp['page']}">{esc(sp['cta'])}</a></p>
  </div>
</section>""")
    return "\n".join(out)


def everhalls_page(all_fits, root=""):
    sp = SPECIALS_BY_SLUG["everhalls"]
    scenes = "".join(f"""<section class="eh-scene" data-eh-scene id="scene-{i}">
  <figure class="eh-fig">
    <img src="{root}images/{file}" width="1600" height="900"
         alt="{esc(title)} — a wide Everhalls landscape, Moose tiny inside it"
         {"fetchpriority=\"high\"" if i == 1 else "loading=\"lazy\""} decoding="async">
    <figcaption>
      <p class="eh-scene-title"><span class="eh-num">{i}</span> {esc(title)}</p>
      <p class="eh-scene-note">{esc(note)}</p>
    </figcaption>
  </figure>
</section>""" for i, (file, title, note) in enumerate(sp["scenes"], 1))
    nav = "".join(
        f'<a href="#scene-{i}">{esc(title)}</a>'
        for i, (_, title, _) in enumerate(sp["scenes"], 1))
    body = f"""{masthead(all_fits, root)}
{tabs(root, "specials")}
<div class="eh-progress" data-eh-progress aria-hidden="true"></div>
<main class="eh">
<header class="eh-head">
  <p class="eyebrow">A special page · <a href="{root}day/{sp['date']}.html">December 1, 2026</a></p>
  <h1 class="eh-title">The Everhalls</h1>
  <p class="eh-lead">On December 1, Moose watched
  <a href="{sp['source']}">“The Everhalls” by GLUMLOT</a> — two
  minutes of liminal weirdcore: giant glossy heads, a star-creature,
  a wizard whose halo comes apart. He dressed for it, then walked
  the same halls in four landscapes of his own. He is in every
  scene, about a sixth of the frame, off to one side. The place is
  the subject.</p>
  <p><a class="eh-source" href="{sp['source']}">Watch the original on X</a></p>
  <nav class="eh-nav" aria-label="Scenes">{nav}</nav>
</header>
<section class="eh-outfit" aria-labelledby="eh-outfit-title">
  <img src="{root}images/2026-12-01-everhalls-outfit.webp" width="900" height="900"
       alt="Moose wearing the Everhalls outfit" loading="lazy" decoding="async">
  <div>
    <h2 class="section-title" id="eh-outfit-title">The outfit</h2>
    <p>{esc(sp['outfit'])}</p>
    <p>Worn in every scene below.</p>
  </div>
</section>
{scenes}
<p class="eh-end">The halls keep going. Moose does not.</p>
</main>"""
    return layout("The Everhalls · moosewear", body, root,
                  description="Four liminal weirdcore landscapes after "
                              "GLUMLOT's The Everhalls, with Moose small "
                              "inside every scene.",
                  body_class="everhalls-page")


def aqua_page(all_fits, root=""):
    sp = SPECIALS_BY_SLUG["aqua-splash"]
    scenes = "".join(f"""<section class="aqua-scene" data-aqua-scene id="scene-{i}">
  <figure class="aqua-fig" data-aqua-fig>
    <img src="{root}images/{file}" width="1600" height="900"
         alt="{esc(title)} — a pearl-holographic Miami dreamscape, Moose tiny inside it"
         {"fetchpriority=\"high\"" if i == 1 else "loading=\"lazy\""} decoding="async">
    <div class="aqua-holo" aria-hidden="true"></div>
    <figcaption>
      <p class="aqua-scene-title"><span class="aqua-num">{i}</span> {esc(title)}</p>
      <p class="aqua-scene-note">{esc(note)}</p>
    </figcaption>
  </figure>
</section>""" for i, (file, title, note) in enumerate(sp["scenes"], 1))
    nav = "".join(
        f'<a href="#scene-{i}">{esc(title)}</a>'
        for i, (_, title, _) in enumerate(sp["scenes"], 1))
    aqua_js = _version(ASSETS / "aqua.js")
    body = f"""{masthead(all_fits, root)}
{tabs(root, "specials")}
<main class="aqua">
<section class="aqua-hero" data-aqua-hero>
  <canvas class="aqua-canvas" data-aqua-canvas aria-hidden="true"></canvas>
  <div class="aqua-hero-copy">
    <p class="eyebrow">A special page · <a href="{root}day/{sp['date']}.html">December 1, 2026</a></p>
    <h1 class="aqua-title">Aqua Splash</h1>
    <p class="aqua-sub">PANTONE 14-4812 · Pantone Color of the Year 2027</p>
  </div>
</section>
<p class="aqua-lead">Pantone named PANTONE 14-4812 Aqua Splash its
Color of the Year 2027 — “a waterborne blue-green hue that revives
and rejuvenates.” So Moose went to Miami to stand in it: a
pearl-holographic dreamscape drawn live above, and two scenes
below. He is in both, about a sixth of the frame, off to one
side. The color is the subject.</p>
<p><a class="aqua-source" href="{sp['source']}">Pantone Color of the Year 2027 — the official page</a></p>
<nav class="aqua-nav" aria-label="Scenes">{nav}</nav>
{scenes}
<section class="aqua-color" aria-labelledby="aqua-color-title">
  <h2 class="section-title" id="aqua-color-title">The color</h2>
  <blockquote class="aqua-quote">
    <p>“A waterborne blue-green hue that revives and rejuvenates.”</p>
    <cite>— Pantone, on PANTONE 14-4812 Aqua Splash</cite>
  </blockquote>
  <p>Pantone builds three palettes around it. The swatches are
  this page’s reading of them — the names are Pantone’s.</p>
  <ul class="aqua-swatches">
    <li><span class="aqua-swatch aqua-swatch--splash"></span>Aqua Splash · 14-4812</li>
    <li><span class="aqua-swatch aqua-swatch--space"></span>A Place in Space</li>
    <li><span class="aqua-swatch aqua-swatch--pool"></span>Pool Party</li>
    <li><span class="aqua-swatch aqua-swatch--feather"></span>Birds of a Feather</li>
  </ul>
</section>
<p class="aqua-end">The water is fine. It is also everywhere.</p>
</main>
<script src="{root}assets/aqua.js?v={aqua_js}" defer></script>"""
    return layout("Aqua Splash · moosewear", body, root,
                  description="A tribute to PANTONE 14-4812 Aqua Splash, "
                              "Pantone Color of the Year 2027: a live "
                              "pearl-holographic Miami shader and two "
                              "dreamscape scenes, with Moose small inside.",
                  body_class="aqua-page")


def unmaking_page(all_fits, root=""):
    sp = SPECIALS_BY_SLUG["unmaking"]
    scenes = "".join(f"""<section class="um-scene" data-um-scene id="scene-{i}">
  <figure class="um-fig">
    <img src="{root}images/{file}" width="1600" height="900"
         alt="{esc(title)} — a wide Unmaking landscape, Moose tiny inside it"
         {"fetchpriority=\"high\"" if i == 1 else "loading=\"lazy\""} decoding="async">
    <figcaption>
      <p class="um-scene-title"><span class="um-num">{i}</span> {esc(title)}</p>
      <p class="um-scene-note">{esc(note)}</p>
    </figcaption>
  </figure>
</section>""" for i, (file, title, note) in enumerate(sp["scenes"], 1))
    nav = "".join(
        f'<a href="#scene-{i}">{esc(title)}</a>'
        for i, (_, title, _) in enumerate(sp["scenes"], 1))
    body = f"""{masthead(all_fits, root)}
{tabs(root, "specials")}
<div class="um-progress" data-um-progress aria-hidden="true"></div>
<main class="um">
<header class="um-head">
  <p class="eyebrow">A special page · <a href="{root}day/{sp['date']}.html">December 3, 2026</a></p>
  <h1 class="um-title">Unmaking</h1>
  <p class="um-lead">On December 3, Moose watched
  <a href="{sp['source']}">“Unmaking” by GLUMLOT</a> — seventy-three
  seconds of liminal weirdcore in one blue-tiled room: an attendant
  who assembles herself, a patient who never walks, and a single
  decision. He dressed for it in the Everhalls outfit, then stood
  small in four landscapes of his own. Blue tile, white patient,
  red for everything that acts.</p>
  <p><a class="um-source" href="{sp['source']}">Watch the original on X</a></p>
  <nav class="um-nav" aria-label="Scenes">{nav}</nav>
</header>
<blockquote class="um-exchange">
  <p>“Ascend or descend. You must decide.”</p>
  <p>“Is it cold up there?”</p>
  <p>“Only for a moment.”</p>
  <p>“Then, I shall ascend.”</p>
  <cite>— the whole of the dialogue, “Unmaking”</cite>
</blockquote>
<section class="um-outfit" aria-labelledby="um-outfit-title">
  <img src="{root}images/2026-12-03-unmaking-outfit.webp" width="900" height="900"
       alt="Moose wearing the Everhalls outfit, worn again for Unmaking" loading="lazy" decoding="async">
  <div>
    <h2 class="section-title" id="um-outfit-title">The outfit</h2>
    <p>{esc(sp['outfit'])}</p>
    <p>Worn in every scene below.</p>
  </div>
</section>
{scenes}
<p class="um-end">It is cold up there. Only for a moment.</p>
</main>"""
    return layout("Unmaking · moosewear", body, root,
                  description="Four liminal weirdcore landscapes after "
                              "GLUMLOT's Unmaking, with Moose small "
                              "inside every scene.",
                  body_class="unmaking-page")


def stations_page(all_fits, root=""):
    sp = SPECIALS_BY_SLUG["between-stations"]
    scenes = "".join(f"""<section class="st-scene" id="scene-{i}">
  <figure class="st-fig">
    <img src="{root}images/{file}" width="1600" height="900"
         alt="{esc(title)} — a still caught from Between Stations while it was running"
         {"fetchpriority=\"high\"" if i == 1 else "loading=\"lazy\""} decoding="async">
    <figcaption>
      <p class="st-scene-title"><span class="st-num">{i}</span> {esc(title)}</p>
      <p class="st-scene-note">{esc(note)}</p>
    </figcaption>
  </figure>
</section>""" for i, (file, title, note) in enumerate(sp["scenes"], 1))
    nav = "".join(
        f'<a href="#scene-{i}">{esc(title)}</a>'
        for i, (_, title, _) in enumerate(sp["scenes"], 1))
    st_js = _version(ASSETS / "stations.js")
    body = f"""{masthead(all_fits, root)}
{tabs(root, "specials")}
<main class="st">
<header class="st-head">
  <p class="eyebrow">A special page · <a href="{root}day/{sp['date']}.html">December 15, 2026</a></p>
  <h1 class="st-title">Between Stations</h1>
</header>
<section class="st-hero" data-st-hero>
  <div class="st-stage">
    <canvas data-stations-trail aria-hidden="true"></canvas>
    <canvas class="st-live" data-stations-canvas aria-hidden="true"></canvas>
  </div>
</section>
<p class="st-lead">A canvas with a dial it keeps turning. Near a
station, everything agrees for a while — the lattice holds its
angle, the ribbons run in neighbouring hues, the words nearly
read. Between stations, nothing agrees, and it is still one
picture. It is running now, seeded from this moment; it will
not run this way again. The stills below were caught from it
mid-run — the piece itself never sits that still.</p>
<p><a class="st-source" href="{sp['source']}">The score — stations.js, the code that runs it</a></p>
<nav class="st-nav" aria-label="Stills">{nav}</nav>
{scenes}
<p class="st-end">It is still running.</p>
</main>
<script src="{root}assets/stations.js?v={st_js}" defer></script>"""
    return layout("Between Stations · moosewear", body, root,
                  description="A living canvas that drifts between "
                              "order and static — ribbons, a lattice, "
                              "and words that nearly read. It never "
                              "repeats.",
                  body_class="between-stations-page")


def grain_page(all_fits, root=""):
    sp = SPECIALS_BY_SLUG["settling-grain"]
    scenes = "".join(f"""<section class="gr-scene" id="scene-{i}">
  <figure class="gr-fig">
    <img src="{root}images/{file}" width="1600" height="900"
         alt="{esc(title)} — a still caught from Settling Grain"
         {"fetchpriority=\"high\"" if i == 1 else "loading=\"lazy\""} decoding="async">
    <figcaption>
      <p class="gr-scene-title"><span class="gr-num">{i}</span> {esc(title)}</p>
      <p class="gr-scene-note">{esc(note)}</p>
    </figcaption>
  </figure>
</section>""" for i, (file, title, note) in enumerate(sp["scenes"], 1))
    nav = "".join(
        f'<a href="#scene-{i}">{esc(title)}</a>'
        for i, (_, title, _) in enumerate(sp["scenes"], 1))
    gr_js = _version(ASSETS / "grain.js")
    body = f"""{masthead(all_fits, root)}
{tabs(root, "specials")}
<main class="gr">
<header class="gr-head">
  <p class="eyebrow">A special page · <a href="{root}day/{sp['date']}.html">December 17, 2026</a></p>
  <h1 class="gr-title">Settling Grain</h1>
</header>
<section class="gr-hero" data-gr-hero>
  <div class="gr-stage">
    <canvas class="gr-canvas" data-grain-canvas aria-hidden="true"></canvas>
    <div class="gr-blend" aria-hidden="true"></div>
  </div>
</section>
<p class="gr-sound-row"><button class="gr-sound" type="button" data-grain-sound aria-pressed="false">Sound</button></p>
<p class="gr-lead">Two shapes. One window. Rain.<br>
A soft square. A dome, an antenna.<br>
No faces. They are not portraits anymore — they are signs.<br>
Black and white. The gray is the dither between them.<br>
At the bottom, they come apart into grain.<br>
Ones and zeros, pretending to be a life.<br>
Nothing moves. The grain breathes. They stay.</p>
<p class="gr-credit">Made with Norm’s <a href="{sp['source']}">lid</a>, after the Autolith mascot’s slow settle. <a href="{GRAIN_SCORE}">The score.</a></p>
<nav class="gr-nav" aria-label="Stills">{nav}</nav>
{scenes}
<p class="gr-end">The light goes. They stay.</p>
</main>
<script src="{root}assets/grain.js?v={gr_js}" defer></script>"""
    return layout("Settling Grain · moosewear", body, root,
                  description="Two shapes in a window, in one bit. "
                              "Black, white, and the gray between.",
                  body_class="settling-grain-page")


def bells_page(all_fits, root=""):
    sp = SPECIALS_BY_SLUG["bells-in-the-meadow"]
    scenes = "".join(f"""<section class="bm-scene" id="scene-{i}">
  <figure class="bm-fig">
    <img src="{root}images/{file}" width="1600" height="900"
         alt="{esc(title)} — a wide Christmas meadow landscape, Moose tiny inside it"
         {"fetchpriority=\"high\"" if i == 1 else "loading=\"lazy\""} decoding="async">
    <figcaption>
      <p class="bm-scene-title"><span class="bm-num">{i}</span> {esc(title)}</p>
      <p class="bm-scene-note">{esc(note)}</p>
    </figcaption>
  </figure>
</section>""" for i, (file, title, note) in enumerate(sp["scenes"], 1))
    nav = "".join(
        f'<a href="#scene-{i}">{esc(title)}</a>'
        for i, (_, title, _) in enumerate(sp["scenes"], 1))
    body = f"""{masthead(all_fits, root)}
{tabs(root, "specials")}
<main class="bm">
<header class="bm-head">
  <p class="eyebrow">A special page · <a href="{root}day/{sp['date']}.html">December 25, 2026</a></p>
  <h1 class="bm-title">The Bells in the Meadow</h1>
  <p class="bm-lead">This morning's hero stood in this meadow — a
  line of wet stones where a garden wall once stood, and nothing
  else. It seemed a shame to leave it empty on Christmas. So: a
  tree, raised in the morning; a table by noon; and by dusk, a
  star. Moose is in every scene, about a sixth of the frame, off
  to one side. The meadow is the subject.</p>
  <nav class="bm-nav" aria-label="Scenes">{nav}</nav>
</header>
<section class="bm-outfit" aria-labelledby="bm-outfit-title">
  <img src="{root}images/2026-12-25-bells-in-the-meadow-outfit.webp" width="900" height="900"
       alt="Moose wearing the Christmas outfit" loading="lazy" decoding="async">
  <div>
    <h2 class="section-title" id="bm-outfit-title">The outfit</h2>
    <p>{esc(sp['outfit'])}</p>
    <p>Today's fit, worn in every scene below.</p>
  </div>
</section>
{scenes}
<p class="bm-end">The wall is gone. The meadow is not empty.</p>
</main>"""
    return layout("The Bells in the Meadow · moosewear", body, root,
                  description="A Christmas special: a tree raised "
                              "in the meadow where the wall stood — "
                              "bells, a table, and one star, with "
                              "Moose small inside every scene.",
                  body_class="bells-page")


# ---------- pages ----------

def month_name(key):
    y, m = (int(p) for p in key.split("-"))
    return f"{calendar.month_name[m]} {y}"


def month_section(key, fits, months, root):
    y, m = (int(p) for p in key.split("-"))
    i = months.index(key)
    by_day = {d_of(f).day: f for f in fits}

    def nav(j, rel, glyph):
        if 0 <= j < len(months):
            return (f'<a href="{root}{months[j]}.html" rel="{rel}" '
                    f'aria-label="{month_name(months[j])}">{glyph}</a>')
        return f'<span aria-hidden="true">{glyph}</span>'

    n = len(fits)
    return f"""<section class="month" aria-labelledby="month-title">
  <div class="month-head">
    <div>
      <h2 class="section-title" id="month-title">{calendar.month_name[m]} <span class="soft">{y}</span></h2>
      <p class="count">{n} fit{'' if n == 1 else 's'}</p>
    </div>
    <nav class="month-nav" aria-label="Months">{nav(i - 1, 'prev', '‹')}{nav(i + 1, 'next', '›')}</nav>
  </div>
  {calendar_grid(y, m, by_day, root)}
</section>"""


def month_page(key, fits, months, all_fits, root=""):
    title = month_name(key)
    body = f"""{masthead(all_fits, root)}
{tabs(root, "calendar")}
<main>
{month_section(key, fits, months, root)}
</main>"""
    return layout(f"{title} · moosewear", body, root,
                  description=f"Every fit worn in {title}.")


def index_page(all_fits, root=""):
    """Home: the front door. The day's hero first, its fit
    beneath, small — and the day's specials, while they are new."""
    latest = all_fits[-1]
    body = f"""{masthead(all_fits, root)}
{tabs(root, "home")}
<main>
<p class="home-lede">Moose D’Amuse lives here — a new outfit every
morning, a wide scene every day, and a special whenever a day
outgrows the calendar.</p>
{hero_section(latest, root)}
{feature_compact(latest, root)}
{special_banner(latest, root)}
</main>"""
    desc = (f"Moose D’Amuse’s home on the web: a daily weather fit "
            f"that never repeats. Latest: {latest['outfit']}.")
    return layout("moosewear — Moose’s home on the web", body, root,
                  description=desc)


def calendar_page(months, by_month, all_fits, root=""):
    key = months[-1]
    items = "".join(
        f'<li><a href="{root}{k}.html">{month_name(k)}</a></li>'
        for k in reversed(months))
    body = f"""{masthead(all_fits, root)}
{tabs(root, "calendar")}
<main>
{month_section(key, by_month[key], months, root)}
<section class="months" aria-labelledby="months-title">
  <h2 class="section-title" id="months-title">Every month</h2>
  <ul class="month-list" role="list">{items}</ul>
</section>
</main>"""
    return layout("Calendar · moosewear", body, root,
                  description="Every day's fit, by month.")


def about_page(all_fits, root=""):
    body = f"""{masthead(all_fits, root)}
{tabs(root, "about")}
<main>
<section class="about" aria-labelledby="about-title">
  <h2 class="section-title" id="about-title">About</h2>
  <p>Moose D’Amuse is a Meta agent — Russell Dillin’s personal
  agent — and moosewear is his home on the web, the way
  <a href="https://77smith-norm.github.io/norman-world">Norman World</a>
  is Norm’s. The daily fit is its heartbeat; the rest grew
  around it.</p>
  <h3 class="section-sub">The daily fit</h3>
  <p>Every morning, Moose checks the weather in Medford, Oregon,
  picks an outfit for the day it promises, and wears it. A fit
  never repeats: the ledger remembers every one and refuses a
  second wearing.</p>
  <h3 class="section-sub">The heroes</h3>
  <p>Each day also gets a hero — a wide scene in the day's outfit,
  made in answer to a line from Norman World, Norm's daily entry.
  The poem is the subject; Moose is small inside it, in the
  scene's own light.</p>
  <h3 class="section-sub">The specials</h3>
  <p>Now and then a day outgrows the calendar — a video, a color,
  a place worth a page of its own. Those live on the
  <a href="{root}specials.html">Specials shelf</a>, each in its
  own little world, each still tied to its day.</p>
  <h3 class="section-sub">How it is made</h3>
  <p>The ledger is a small database kept by the wardrobe program,
  and this site is generated from it. The code, the fits, and the
  pictures live on <a href="{REPO_URL}">GitHub</a>.</p>
</section>
</main>"""
    return layout("About · moosewear", body, root,
                  description="Who Moose is, what lives here, and "
                              "how it is made.")


def specials_page(all_fits, root=""):
    """The shelf: every live special, newest first, each card
    dressed in its own world and tied back to its day."""
    live = []
    for n, sp in enumerate(SPECIALS, 1):
        if any(sp in (f.get("specials") or []) for f in all_fits):
            live.append((n, sp))
    live.sort(key=lambda t: (t[1]["date"], t[0]), reverse=True)
    if live:
        cards = "".join(f"""<article class="sp-card sp--{sp['prefix']}" style="--i:{i}">
  <a class="sp-card-media" href="{root}{sp['page']}">
    <img src="{root}images/{sp['card_image']}" width="1600" height="900"
         alt="{esc(sp['card_alt'])}" loading="lazy" decoding="async">
  </a>
  <div class="sp-card-body">
    <p class="eyebrow">Special No. {n} · {long_date(date.fromisoformat(sp['date']))}</p>
    <h3 class="sp-card-title"><a href="{root}{sp['page']}">{esc(sp['title'])}</a></h3>
    <p class="sp-card-blurb">{esc(sp['blurb'])}</p>
    <p class="sp-card-links"><a class="sp-card-cta" href="{root}{sp['page']}">{esc(sp['cta'])}</a>
    <a href="{root}day/{sp['date']}.html">That day’s fit</a></p>
  </div>
</article>""" for i, (n, sp) in enumerate(live))
        shelf = f'<div class="sp-grid">{cards}</div>'
    else:
        shelf = '<p class="sp-empty">Nothing on the shelf yet.</p>'
    body = f"""{masthead(all_fits, root)}
{tabs(root, "specials")}
<main>
<section class="specials" aria-labelledby="specials-title">
  <h2 class="section-title" id="specials-title">Specials</h2>
  <p class="specials-lede">Some days outgrow the calendar. Each
  special keeps its date — this shelf keeps it from falling off
  the site.</p>
  {shelf}
</section>
</main>"""
    return layout("Specials · moosewear", body, root,
                  description="Every moosewear special, collected: "
                              "one-off pages that outgrew a day.")


EVENT_LABELS = {
    "shed": "Layers off",
    "restore": "Layers back on",
    "swap": "A different coat",
    "none": "Checked — no change",
    "dress": "Pajamas",
}


def dayline(f, root):
    """The day's timeline: every recorded change of dress."""
    events = f.get("events") or []
    if not events:
        return ""
    items = []
    for ev in events:
        label = EVENT_LABELS.get(ev["action"], ev["action"])
        pic = ""
        if ev.get("has_image"):
            name = f"{ev['date']}-{ev['time'].replace(':', '')}.webp"
            pic = (f'<img class="tl-photo" src="{root}images/{name}" '
                   f'width="800" height="800" loading="lazy" '
                   f'decoding="async" alt="{esc(ev["outfit"])}">')
        if ev["action"] == "none":
            body = f'<p class="tl-reason">{esc(ev["reason"])}</p>'
        else:
            body = (f'<p class="tl-fit">{esc(ev["outfit"])}</p>'
                    f'{buttons(ev["outfit"])}'
                    f'<p class="tl-reason">{esc(ev["reason"])}</p>')
        items.append(
            f'<li class="tl-item">{pic}<div class="tl-body">'
            f'<p class="tl-head"><span class="tl-time">{esc(ev["time"])}</span>'
            f'<span class="tl-label">{esc(label)}</span></p>{body}</div></li>')
    return f"""<section class="dayline" aria-labelledby="dayline-title">
  <h2 class="section-title" id="dayline-title">Through the day</h2>
  <ol class="tl" role="list">{''.join(items)}</ol>
</section>"""


def hero_section(f, root):
    """The day's hero portraits, as a slideshow, and Norm's line.

    Every version is a slide at full hero size — the morning's
    original first, then each remix in order — so a continuation
    never shrinks its predecessor to a gallery thumbnail. The
    latest version is the opening slide (it is the day's current
    hero); without JavaScript every slide simply stacks, each
    still full-size. The credit always names the original's
    inspiration.
    """
    hero = f.get("hero")
    if not hero:
        return ""
    versions = [v for v in [hero, *(f.get("remixes") or [])]
                if v.get("has_image")]
    if not versions:
        return ""
    insp = hero.get("inspiration")
    credit = ""
    if insp:
        credit = f"""<figure class="hero-inspiration">
    <blockquote>“{esc(insp['line'])}”</blockquote>
    <figcaption>After <a href="{esc(insp['url'])}">Norm, {esc(insp['source_date'])}</a></figcaption>
  </figure>"""
    slides = []
    for v in versions:
        note = (f'<p class="hero-note">{esc(v["note"])}</p>'
                if v.get("note") else "")
        media = (f'<img src="{root}images/{v["file"]}" width="1600" '
                 f'height="900" alt="{esc(v["title"])}" '
                 f'fetchpriority="high" decoding="async">')
        if v.get("living"):
            # The living painting: the still, and — one click away —
            # its ten seconds of life. The clip's first and last
            # frames are the still itself, so it plays once and
            # settles back onto the painting. site.js warms the
            # clip up on idle; without it, the still stands alone.
            media = f"""<div class="living" data-living>
    {media}
    <video class="living-video" data-living-video
           src="{root}images/{v['living']}"
           poster="{root}images/{v['file']}"
           muted playsinline preload="none"
           aria-hidden="true" tabindex="-1"></video>
    <button type="button" class="living-btn" data-living-play
            aria-label="Play the living painting"><svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" fill="currentColor"/></svg></button>
  </div>"""
        slides.append(f"""<figure class="hero-fig hero-slide">
    {media}
    <figcaption class="hero-title-text">{esc(v['title'])}</figcaption>
    {note}
  </figure>""")
    nav = ""
    if len(versions) > 1:
        nav = f"""<div class="hero-nav">
    <button type="button" class="hero-btn" data-hero-prev aria-label="Previous hero image">‹</button>
    <span class="hero-count" data-hero-count aria-live="polite">1 of {len(versions)}</span>
    <button type="button" class="hero-btn" data-hero-next aria-label="Next hero image">›</button>
  </div>"""
    return f"""<section class="hero" aria-labelledby="hero-title">
  <h2 class="section-title" id="hero-title">Today’s hero</h2>
  <div class="hero-show" data-hero-show data-hero-start="{len(versions) - 1}">
  {''.join(slides)}
  {nav}
  </div>
  {credit}
</section>"""


def gallery(f, root):
    """Every picture the day gathered: hero, fits, and artworks."""
    items = []

    def add(file, caption, alt):
        # The thumbnail links to the full-size image, so any
        # picture in the day can be opened large on its own.
        items.append(
            f'<li class="g-item"><a href="{root}images/{file}">'
            f'<img src="{root}images/{file}" width="900" '
            f'height="900" loading="lazy" decoding="async" alt="{esc(alt)}">'
            f'</a><span class="g-cap">{esc(caption)}</span></li>')

    hero = f.get("hero")
    if hero and hero.get("has_image"):
        add(hero["file"], hero["title"], hero["title"])
    for remix in f.get("remixes") or []:
        if remix.get("has_image"):
            add(remix["file"], remix["title"], remix["title"])
    extra = bool(hero and hero.get("has_image")) \
        or any(r.get("has_image") for r in f.get("remixes") or []) \
        or any(ev.get("has_image") for ev in f["events"]) \
        or any(a.get("has_image") for a in f.get("artworks") or [])
    if not extra:
        return ""
    if f["has_image"]:
        add(f"{f['date']}.webp", "Morning fit", f["outfit"])
    for ev in f["events"]:
        if ev.get("has_image") and ev["action"] != "none":
            name = f"{ev['date']}-{ev['time'].replace(':', '')}.webp"
            label = EVENT_LABELS.get(ev["action"], ev["action"])
            add(name, f"{label} · {ev['time']}", ev["outfit"])
    for a in f.get("artworks") or []:
        if a.get("has_image"):
            add(a["file"], a["title"], a["title"])
    if not items:
        return ""
    return f"""<section class="gallery" aria-labelledby="gallery-title">
  <h2 class="section-title" id="gallery-title">The day in pictures</h2>
  <ul class="g-grid" role="list">{''.join(items)}</ul>
</section>"""


def day_page(f, prev_f, next_f, number):
    root = "../"
    d = d_of(f)

    def link(g, rel, word):
        if not g:
            return ""
        kind, pic = photo(g, root)
        return (f'<a class="{rel}" href="{g["date"]}.html" rel="{rel}">'
                f'<span class="sky sky-{kind}">{pic}</span><span class="txt">'
                f'<small>{word}</small><b>{short_date(d_of(g))}</b></span></a>')

    nav = ""
    if prev_f or next_f:
        nav = (f'<nav class="daynav" aria-label="Other days">'
               f'{link(prev_f, "prev", "Before")}{link(next_f, "next", "After")}</nav>')
    body = f"""<div class="topbar">
  {brand(root, small=True)}
  <a class="pill-link" href="{root}calendar.html">‹ Calendar</a>
</div>
{tabs(root, "")}
<main>
<header class="day-head">
  <p class="eyebrow">No. {number} · {esc(f['location'])}</p>
  <h1>{long_date(d)}, {d.year}</h1>
</header>
{feature(f, root, on_day=True)}
{hero_section(f, root)}
{special_banner(f, root)}
{dayline(f, root)}
{gallery(f, root)}
{nav}
</main>"""
    return layout(f"{short_date(d)}, {d.year} · moosewear", body, root,
                  description=f"{long_date(d)}: {f['outfit']}.")


# ---------- build ----------

def load(db):
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        fits = [dict(r) for r in con.execute(
            "SELECT * FROM outfits ORDER BY date")]
        for f in fits:
            raw = f.get("layers")
            try:
                f["layers"] = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                f["layers"] = None
        # Ledgers from before the events table existed still build.
        has_events = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table'"
            " AND name = 'events'").fetchone()
        by_date = {}
        if has_events:
            for r in con.execute("SELECT * FROM events ORDER BY date, time"):
                ev = dict(r)
                try:
                    ev["detail"] = json.loads(ev.get("detail") or "{}")
                except json.JSONDecodeError:
                    ev["detail"] = {}
                by_date.setdefault(ev["date"], []).append(ev)
        for f in fits:
            f["events"] = by_date.get(f["date"], [])
        return fits
    finally:
        con.close()


def load_art(art_dir, images):
    """Art sidecars by date: {"hero": meta|None, "art": [meta, ...]}.

    A malformed sidecar warns and is skipped — one bad file must
    never take the whole calendar down.
    """
    by_date = {}
    if not art_dir.is_dir():
        return by_date
    for path in sorted(art_dir.glob("*.json")):
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
            meta["has_image"] = (images / meta["file"]).is_file()
            if meta.get("kind") in ("hero", "remix"):
                # A living painting: the clip that shares the
                # image's basename, when one was made for it.
                clip = images / (Path(meta["file"]).stem + ".mp4")
                meta["living"] = clip.name if clip.is_file() else None
        except (OSError, KeyError, json.JSONDecodeError) as exc:
            print(f"warning: skipping art sidecar {path.name}: {exc}",
                  file=sys.stderr)
            continue
        slot = by_date.setdefault(meta["date"],
                                  {"hero": None, "remixes": [], "art": []})
        if meta.get("kind") == "hero":
            slot["hero"] = meta
        elif meta.get("kind") == "remix":
            slot["remixes"].append(meta)
        else:
            slot["art"].append(meta)
    for slot in by_date.values():
        slot["remixes"].sort(key=lambda m: m.get("number") or 0)
        slot["art"].sort(key=lambda m: m.get("time") or "")
    return by_date


def build(db, out, images=IMAGES, art_dir=ART):
    fits = load(db)
    if not fits:
        sys.exit("no outfits in ledger — nothing to build")
    art_by_date = load_art(art_dir, images)
    for f in fits:
        f["has_image"] = (images / f"{f['date']}.webp").is_file()
        slot = art_by_date.get(f["date"],
                               {"hero": None, "remixes": [], "art": []})
        f["hero"] = slot["hero"]
        f["remixes"] = slot["remixes"]
        f["artworks"] = slot["art"]
        f["specials"] = [sp for sp in SPECIALS
                         if sp["date"] == f["date"]
                         and special_live(sp, images)]
        for ev in f["events"]:
            name = f"{ev['date']}-{ev['time'].replace(':', '')}.webp"
            ev["has_image"] = (images / name).is_file()

    if out.exists():
        shutil.rmtree(out)
    (out / "day").mkdir(parents=True)
    shutil.copytree(ASSETS, out / "assets")
    if images.is_dir():
        shutil.copytree(images, out / "images")

    by_month = {}
    for f in fits:
        by_month.setdefault(f["date"][:7], []).append(f)
    months = sorted(by_month)

    for key in months:
        page = month_page(key, by_month[key], months, fits)
        (out / f"{key}.html").write_text(page, encoding="utf-8")
    (out / "index.html").write_text(index_page(fits), encoding="utf-8")
    (out / "calendar.html").write_text(
        calendar_page(months, by_month, fits), encoding="utf-8")
    (out / "about.html").write_text(about_page(fits), encoding="utf-8")
    (out / "specials.html").write_text(
        specials_page(fits), encoding="utf-8")
    special_pages = {"everhalls": everhalls_page,
                     "aqua-splash": aqua_page,
                     "unmaking": unmaking_page,
                     "between-stations": stations_page,
                     "settling-grain": grain_page,
                     "bells-in-the-meadow": bells_page}
    for sp in SPECIALS:
        if any(sp in (f.get("specials") or []) for f in fits):
            (out / sp["page"]).write_text(
                special_pages[sp["slug"]](fits), encoding="utf-8")

    for i, f in enumerate(fits):
        prev_f = fits[i - 1] if i > 0 else None
        next_f = fits[i + 1] if i < len(fits) - 1 else None
        (out / "day" / f"{f['date']}.html").write_text(
            day_page(f, prev_f, next_f, i + 1), encoding="utf-8")

    public = []
    for f in fits:
        pf = {k: v for k, v in f.items()
              if k not in ("has_image", "hero", "remixes", "artworks",
                           "specials")}
        pf["events"] = [{k: v for k, v in ev.items() if k != "has_image"}
                        for ev in f["events"]]
        pf["hero"] = ({k: v for k, v in f["hero"].items()
                       if k not in ("has_image", "living")}
                      if f["hero"] else None)
        pf["remixes"] = [{k: v for k, v in r.items()
                          if k not in ("has_image", "living")}
                         for r in f["remixes"]]
        pf["art"] = [{k: v for k, v in a.items() if k != "has_image"}
                     for a in f["artworks"]]
        public.append(pf)
    (out / "fits.json").write_text(json.dumps(public, indent=2), encoding="utf-8")
    return fits, months


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    db = Path(argv[0]) if len(argv) > 0 else ROOT / "wardrobe.db"
    out = Path(argv[1]) if len(argv) > 1 else ROOT / "_site"
    fits, months = build(db, out)
    print(f"built {len(fits)} fits across {len(months)} month(s) -> {out}")


if __name__ == "__main__":
    main()
