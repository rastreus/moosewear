"""Artworks for the daily fit: the hero portrait and the day's gallery.

Every fit day may carry art alongside its photos:

  hero   one wide 16:9 painterly scene with the wearer small inside
         it in the day's outfit, made in answer to the poetic line
         from Norm's Norman World entry for the previous calendar
         day (see find_inspiration).
         File: images/<date>-hero.webp — one per date, like the
         outfit itself.
  remix  when the weather changes the outfit mid-day, the hero is
         remade: not the wearer swapped into the same scene, but
         the scene itself reimagined around the new outfit, from
         the original hero as its reference. File:
         images/<date>-hero-<n>.webp, titled as the hero's title
         plus the roman numeral — "The Light Waits Anyway II",
         then III, and so on, one per change of dress, in order.
  art    further artworks made as the day goes on.
         File: images/<date>-art-<HHMM>.webp.

The images live in images/ with the fit photos; their metadata —
title, note, and the inspiration they answer — lives in a sidecar
per artwork, art/<stem>.json, written only through this module
(the CLI's `art record`), with the ledger's slot semantics: an
identical re-record is a no-op, a different record for the same
stem is refused.

Norm's line is a courtesy, never a dependency. find_inspiration
walks back from the previous calendar day to the most recent entry
that carries a line, and returns None when none does — the hero is
then made from the outfit and the weather alone, and the day's fit
never waits on another site's diary.
"""

import html as html_lib
import json
import re
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ART_DIR = PROJECT_ROOT / "art"
DEFAULT_IMAGES_DIR = PROJECT_ROOT / "images"

NORM_BASE = "https://77smith-norm.github.io/norman-world"
KINDS = ("hero", "remix", "art")

# The hero/remix prompt composers carry the same hard image rules
# as the dress composer (see wardrobe.anchor): no animal features
# despite the name Moose, and no text anywhere in the image.
# Imported here so the words can never drift between composers.
from wardrobe.anchor import NO_ANIMAL_FEATURES, NO_TEXT  # noqa: E402


# The scene is the subject (Russell's direction, 2026-11-30, after
# Norman World's portrait round 2): a wide 16:9 landscape, and the
# wearer small inside it — a figure in a world, not a portrait with
# a backdrop. Measured, the way Norm's gates measure: a small share
# of the frame, off-centre, in the scene's own light.
SCENE_FRAMING = (
    "Compose a wide 16:9 landscape scene, painterly and dynamic, "
    "with foreground, middle distance and far distance in layered "
    "depth: the scene is the subject. Moose is small within it — "
    "a minor figure no more than about one sixth of the frame's "
    "height, placed off-centre, inside the scene's world and doing "
    "something in it, the scene's own light falling on him. Never "
    "a close-up, never centred, never larger than the scene "
    "around him.")


def hero_prompt(identity_spec, scene, outfit=""):
    """The one canonical hero instruction.

    Deterministic, like dress_prompt: the identity clause is the
    anchor manifest's spec verbatim, and the hard image rules are
    always appended — a hero prompt retyped into a schedule would
    drift, which is how 2026-11-29's heroes gained ears, antlers,
    and background signage.
    """
    parts = ["One painterly hero scene of Moose, "
             f"{identity_spec}.", SCENE_FRAMING]
    if outfit and outfit.strip():
        parts.append(f"Moose wears exactly this outfit: "
                     f"{outfit.strip().rstrip('.')}.")
    parts.append(f"Scene: {scene.strip().rstrip('.')}.")
    parts.append(NO_ANIMAL_FEATURES)
    parts.append(NO_TEXT)
    return " ".join(parts)


def remix_prompt(identity_spec, scene, outfit=""):
    """The one canonical remix instruction: the hero, reimagined."""
    parts = ["Reimagine the referenced hero "
             "scene, evolved: "
             "the same world, a new composition, not the wearer "
             "pasted into the old scene. Moose, "
             f"{identity_spec}.", SCENE_FRAMING]
    if outfit and outfit.strip():
        parts.append(f"Moose wears exactly this new outfit: "
                     f"{outfit.strip().rstrip('.')}.")
    parts.append(f"Scene as it now stands: {scene.strip().rstrip('.')}.")
    parts.append(NO_ANIMAL_FEATURES)
    parts.append(NO_TEXT)
    return " ".join(parts)

_ROMAN_STEPS = ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))


def roman(n):
    """A small roman numeral (1-39), for remix titles: II, III, IV…"""
    if not isinstance(n, int) or not 1 <= n <= 39:
        return None
    out = ""
    for value, glyph in _ROMAN_STEPS:
        while n >= value:
            out += glyph
            n -= value
    return out

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_SENTIMENT_RE = re.compile(
    r'<section[^>]*class="sentiment"[^>]*>(.*?)</section>',
    re.DOTALL | re.IGNORECASE)
_OG_DESC_RE = re.compile(
    r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"',
    re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")


class ArtConflict(Exception):
    """A different artwork already holds this stem (or the day's hero)."""


def stem_for(day, kind, time=None, number=None):
    """The image/sidecar stem for an artwork, or None if malformed."""
    if not _DATE_RE.match(day or ""):
        return None
    if kind == "hero":
        return f"{day}-hero"
    if kind == "remix" and isinstance(number, int) and number >= 2:
        return f"{day}-hero-{number}"
    if kind == "art" and time and _TIME_RE.match(time):
        return f"{day}-art-{time.replace(':', '')}"
    return None


def validate(meta):
    """Problems with an artwork metadata dict; [] means well-formed."""
    problems = []
    day = meta.get("date")
    kind = meta.get("kind")
    stem = stem_for(day, kind, meta.get("time"), meta.get("number"))
    if stem is None:
        problems.append(
            f"BAD ART: date/kind/time/number do not name an artwork: "
            f"date={day!r} kind={kind!r} time={meta.get('time')!r} "
            f"number={meta.get('number')!r}")
        return problems
    if meta.get("file") != f"{stem}.webp":
        problems.append(
            f"BAD ART: file must be {stem}.webp, got {meta.get('file')!r}")
    if not str(meta.get("title") or "").strip():
        problems.append("BAD ART: a title is required")
    insp = meta.get("inspiration")
    if insp is not None:
        if not isinstance(insp, dict):
            problems.append("BAD ART: inspiration must be an object or null")
        else:
            if not _DATE_RE.match(str(insp.get("source_date") or "")):
                problems.append(
                    "BAD ART: inspiration needs a source_date (YYYY-MM-DD)")
            if not str(insp.get("line") or "").strip():
                problems.append("BAD ART: inspiration needs the line itself")
            if not str(insp.get("url") or "").startswith("http"):
                problems.append("BAD ART: inspiration needs its page URL")
    return problems


def sidecar_path(art_dir, meta):
    stem = stem_for(meta["date"], meta["kind"], meta.get("time"),
                    meta.get("number"))
    return Path(art_dir) / f"{stem}.json"


def _day_art(art_dir, day):
    metas, _ = load_art(art_dir)
    return [m for m in metas if m["date"] == day]


def next_remix(art_dir, day):
    """The next remix for a day, or None when no hero is recorded.

    Returns {"number", "title", "file"}: the number is one past
    the day's current hero versions (the hero is I), and the
    title is the hero's title plus the roman numeral.
    """
    metas = _day_art(art_dir, day)
    hero = next((m for m in metas if m["kind"] == "hero"), None)
    if hero is None:
        return None
    number = 2 + sum(1 for m in metas if m["kind"] == "remix")
    return {"number": number,
            "title": f"{hero['title']} {roman(number)}",
            "file": f"{day}-hero-{number}.webp"}


def record_art(art_dir, meta):
    """Write the sidecar. Returns "recorded" or "unchanged".

    Raises ArtConflict when the stem already holds a different
    record, and ValueError when the metadata is malformed. A
    remix must answer a recorded hero, take the next number in
    sequence, and carry the hero's title plus its numeral.
    """
    problems = validate(meta)
    if problems:
        raise ValueError("; ".join(problems))
    art_dir = Path(art_dir)
    if meta["kind"] == "remix":
        expected = next_remix(art_dir, meta["date"])
        if expected is None:
            raise ValueError(
                f"NO HERO recorded for {meta['date']}; a remix "
                "answers the day's hero, so record the hero first.")
        path = sidecar_path(art_dir, meta)
        if not path.is_file():
            if meta["number"] != expected["number"]:
                raise ValueError(
                    f"BAD ART: the next remix for {meta['date']} is "
                    f"number {expected['number']}, not {meta['number']}.")
            if meta["title"] != expected["title"]:
                raise ValueError(
                    f"BAD ART: remix {expected['number']} is titled "
                    f"{expected['title']!r}, not {meta['title']!r}.")
    path = sidecar_path(art_dir, meta)
    if path.is_file():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if existing == meta:
            return "unchanged"
        raise ArtConflict(
            f"ART TAKEN: {path.name} already records a different "
            f"artwork; a recorded artwork is never rewritten.")
    art_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return "recorded"


def load_art(art_dir):
    """(metas, problems): every sidecar in art_dir, heroes first."""
    art_dir = Path(art_dir)
    metas, problems = [], []
    if not art_dir.is_dir():
        return metas, problems
    for path in sorted(art_dir.glob("*.json")):
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            problems.append(f"{path.name}: unreadable sidecar ({exc})")
            continue
        bad = validate(meta)
        if bad:
            problems.append(f"{path.name}: " + "; ".join(bad))
            continue
        metas.append(meta)
    metas.sort(key=lambda m: (m["date"], KINDS.index(m["kind"]),
                              m.get("number") or 0, m.get("time") or ""))
    return metas, problems


# ---------- Norm's line ----------

def page_url(day, base=NORM_BASE):
    return f"{base}/pages/{day}.html"


def extract_line(page_html):
    """The entry's poetic line from a Norman World page, or None.

    The line lives in the page's sentiment section; the
    og:description meta carries the same text as a fallback.
    """
    if not page_html:
        return None
    m = _SENTIMENT_RE.search(page_html)
    if m:
        text = html_lib.unescape(_TAG_RE.sub("", m.group(1)))
        text = " ".join(text.split())
        if text:
            return text
    m = _OG_DESC_RE.search(page_html)
    if m:
        text = " ".join(html_lib.unescape(m.group(1)).split())
        if text:
            return text
    return None


def find_inspiration(fetch, day, base=NORM_BASE, max_back=7):
    """Norm's most recent line at or before the day before `day`.

    `fetch(url)` returns (status, text) and may raise; a page that
    is missing, unreachable, or carries no line is simply skipped.
    Returns {"source_date", "line", "url"} or None.
    """
    start = date.fromisoformat(day) if isinstance(day, str) else day
    for back in range(1, max_back + 1):
        candidate = start - timedelta(days=back)
        url = page_url(candidate.isoformat(), base)
        try:
            status, text = fetch(url)
        except Exception:
            continue
        if status != 200:
            continue
        line = extract_line(text)
        if line:
            return {"source_date": candidate.isoformat(),
                    "line": line, "url": url}
    return None


def fetch_page(url, timeout=20):
    """(status, text) for a page; network errors become a status."""
    req = urllib.request.Request(
        url, headers={"User-Agent": "moosewear-art/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except (urllib.error.URLError, OSError):
        return 0, ""
