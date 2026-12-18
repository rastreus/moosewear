"""Tests for the calendar site generator (scripts/build_site.py)."""

import importlib.util
import json
from pathlib import Path

import pytest

from wardrobe import store

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "build_site.py"
spec = importlib.util.spec_from_file_location("build_site", SCRIPT)
site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site)


def entry(day, condition="sunny", outfit="mustard cardigan and rust-orange scarf"):
    return {"date": day, "location": "Testville", "condition": condition,
            "high_f": 70, "low_f": 38, "precip_pct": 40, "outfit": outfit,
            "reason": "Because the weather said so."}


@pytest.fixture()
def built(tmp_path):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    with store.connect(db) as conn:
        store.add_outfit(conn, entry("2026-09-30", "Snow showers"))
        store.add_outfit(conn, entry("2026-10-01", "Dense fog",
                                     outfit='<b>teal</b> "vest" & cream socks'))
        store.add_outfit(conn, entry("2026-10-02", "Partly sunny"))
    (images / "2026-09-30.webp").write_bytes(b"RIFF")
    (images / "2026-10-02.webp").write_bytes(b"RIFF")
    out = tmp_path / "_site"
    site.build(db, out, images=images)
    return out


@pytest.mark.parametrize("condition, kind", [
    ("Sunny", "sunny"),
    ("Clear then mostly cloudy", "partly"),
    ("AM rain showers then mostly cloudy", "rain"),
    ("Scattered thunderstorms", "storm"),
    ("Light snow", "snow"),
    ("Morning fog", "fog"),
    ("Overcast", "cloudy"),
    ("Something unheard of", "cloudy"),
])
def test_sky_of(condition, kind):
    assert site.sky_of(condition) == kind


@pytest.fixture()
def built_with_events(tmp_path):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    with store.connect(db) as conn:
        store.add_outfit(conn, entry("2026-10-03", "Partly cloudy"))
        store.add_event(conn, {
            "date": "2026-10-03", "kind": "layers", "time": "11:27",
            "action": "shed", "outfit": "mustard cardigan, scarf off",
            "reason": "Warmed up.", "detail": {"off": ["jacket"]}})
        store.add_event(conn, {
            "date": "2026-10-03", "kind": "layers", "time": "15:27",
            "action": "none", "outfit": "mustard cardigan, scarf off",
            "reason": "Still mild.", "detail": {}})
        store.add_event(conn, {
            "date": "2026-10-03", "kind": "night", "time": "20:30",
            "action": "dress",
            "outfit": "teal flannel pajamas with cream piping",
            "reason": "Winding down.", "detail": {"temp_f": 44}})
    (images / "2026-10-03.webp").write_bytes(b"RIFF")
    (images / "2026-10-03-2030.webp").write_bytes(b"RIFF")
    out = tmp_path / "_site"
    site.build(db, out, images=images)
    return out


def test_day_page_shows_the_days_timeline(built_with_events):
    page = (built_with_events / "day" / "2026-10-03.html").read_text(
        encoding="utf-8")
    assert "Through the day" in page
    assert "11:27" in page and "Layers off" in page
    assert "Checked — no change" in page and "Still mild." in page
    assert "Pajamas" in page
    assert "teal flannel pajamas" in page
    assert "2026-10-03-2030.webp" in page  # the night photo is used


def test_fits_json_carries_events(built_with_events):
    data = json.loads((built_with_events / "fits.json").read_text(
        encoding="utf-8"))
    (fit,) = [f for f in data if f["date"] == "2026-10-03"]
    assert [e["action"] for e in fit["events"]] == ["shed", "none", "dress"]
    assert "has_image" not in fit["events"][0]


def test_palette_finds_colors_in_order_and_dedupes():
    names = [n for n, _ in site.palette(
        "deep-teal jacket, sage-and-cream plaid, cherry-red boots, teal hat, "
        "cable-knit cream scarf")]
    assert names == ["deep teal", "sage", "cream", "cherry red", "teal"]


def test_palette_is_empty_without_colors():
    assert site.palette("a sturdy waxed-canvas jacket") == []


def test_streak_counts_back_from_latest():
    fits = [entry(d) for d in ("2026-10-01", "2026-10-03", "2026-10-04")]
    assert site.streak(fits) == 2


def test_build_writes_every_page(built):
    for rel in ("index.html", "calendar.html", "about.html",
                "2026-09.html", "2026-10.html", "fits.json",
                "assets/style.css", "assets/site.js",
                "day/2026-09-30.html", "day/2026-10-01.html", "day/2026-10-02.html"):
        assert (built / rel).is_file(), rel


def test_months_link_to_each_other(built):
    sep = (built / "2026-09.html").read_text()
    octo = (built / "2026-10.html").read_text()
    assert 'href="2026-10.html" rel="next"' in sep
    assert 'href="2026-09.html" rel="prev"' in octo


def test_calendar_page_carries_the_latest_month(built):
    page = (built / "calendar.html").read_text(encoding="utf-8")
    assert "October" in page and "2026-10-02.html" in page
    assert 'href="2026-09.html"' in page  # the month index


def test_no_page_has_a_closet(built):
    # Russell removed The closet entirely (2026-11-30): the fits
    # live on their day pages and in the calendar, nowhere else.
    for path in built.rglob("*.html"):
        assert "The closet" not in path.read_text(encoding="utf-8"), path


def test_pages_carry_the_tabbed_nav(built):
    for rel, active in (("index.html", "Home"), ("calendar.html", "Calendar"),
                        ("specials.html", "Specials"), ("about.html", "About")):
        page = (built / rel).read_text(encoding="utf-8")
        assert 'class="tabs"' in page, rel
        assert f'aria-current="page">{active}<' in page, rel
        assert 'href="https://github.com/rastreus/moosewear"' in page, rel


def test_about_page_tells_the_short_story(built):
    page = (built / "about.html").read_text(encoding="utf-8")
    assert "Moose D’Amuse" in page
    assert "Norman World" in page
    assert "Specials shelf" in page


def test_outfit_text_is_escaped(built):
    page = (built / "day" / "2026-10-01.html").read_text()
    assert "<b>teal</b>" not in page
    assert "&lt;b&gt;teal&lt;/b&gt; &quot;vest&quot; &amp; cream socks" in page


def test_missing_photo_gets_a_placeholder(built):
    page = (built / "day" / "2026-10-01.html").read_text()
    assert "no-photo" in page
    assert "images/2026-10-01.webp" not in page


def test_pages_carry_no_filler_copy(built):
    """Clean-copy pass (2026-11-29): strings that restate a label,
    hint at a visible affordance, duplicate a link's destination,
    or repeat an idea stated elsewhere on the page stay cut."""
    pages = [(built / "index.html").read_text(encoding="utf-8"),
             (built / "day" / "2026-10-01.html").read_text(encoding="utf-8")]
    for page in pages:
        for filler in ("See the full look", "tap a day",
                       "Scroll the rail", "Made with felt",
                       "Every morning: check the weather",
                       "Dressed for the weather. Never the same fit twice.",
                       "flip through the days", "% chance",
                       "Why this fit</span>"):
            assert filler not in page, filler


def test_fits_json_is_the_ledger(built):
    fits = json.loads((built / "fits.json").read_text())
    assert [f["date"] for f in fits] == ["2026-09-30", "2026-10-01", "2026-10-02"]
    assert "has_image" not in fits[0]


# ---------- the day's art: hero + gallery ----------

NORM_LINE = ("Nothing is finished — the half-built city, the scarred "
             "stone — and the light waits anyway.")


def _site_with_art(tmp_path, living=False):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    artdir = tmp_path / "art"
    artdir.mkdir()
    with store.connect(db) as conn:
        store.add_outfit(conn, entry("2026-10-01", "Dense fog"))
        store.add_outfit(conn, entry("2026-10-02", "Partly sunny"))
        store.add_event(conn, {
            "date": "2026-10-02", "kind": "night", "time": "20:30",
            "action": "dress", "outfit": "plum velour pajamas",
            "reason": "Winding down.", "detail": {"temp_f": 48}})
    for name in ("2026-10-01.webp", "2026-10-02.webp",
                 "2026-10-02-2030.webp", "2026-10-02-hero.webp",
                 "2026-10-02-art-1527.webp"):
        (images / name).write_bytes(b"RIFF")
    (artdir / "2026-10-02-hero.json").write_text(json.dumps({
        "date": "2026-10-02", "kind": "hero",
        "file": "2026-10-02-hero.webp", "title": "The Waiting Light",
        "note": "Fog, scaffolding, one golden thread.",
        "inspiration": {"source_date": "2026-10-01", "line": NORM_LINE,
                        "url": "https://example.com/pages/2026-10-01.html"},
    }), encoding="utf-8")
    (artdir / "2026-10-02-art-1527.json").write_text(json.dumps({
        "date": "2026-10-02", "kind": "art", "time": "15:27",
        "file": "2026-10-02-art-1527.webp", "title": "Thread study",
        "note": "", "inspiration": None,
    }), encoding="utf-8")
    if living:
        (images / "2026-10-02-hero.mp4").write_bytes(b"\x00\x00\x00\x18ftyp")
    out = tmp_path / "_site"
    site.build(db, out, images=images, art_dir=artdir)
    return out


@pytest.fixture()
def built_with_art(tmp_path):
    return _site_with_art(tmp_path)


@pytest.fixture()
def built_with_living(tmp_path):
    return _site_with_art(tmp_path, living=True)


def test_day_page_features_the_hero_and_credits_norm(built_with_art):
    page = (built_with_art / "day" / "2026-10-02.html").read_text(
        encoding="utf-8")
    assert "Today’s hero" in page
    assert "2026-10-02-hero.webp" in page
    assert "data-hero-prev" not in page  # one version: no slideshow nav
    assert "The Waiting Light" in page
    assert NORM_LINE in page
    assert 'href="https://example.com/pages/2026-10-01.html"' in page


def test_a_living_hero_plays_once_from_its_still(built_with_living):
    # The day page and Home both present the living painting: the
    # still as poster, the clip one click away — never autoplayed,
    # never looped — and the clip itself ships in the build.
    for name in ("day/2026-10-02.html", "index.html"):
        page = (built_with_living / name).read_text(encoding="utf-8")
        assert "data-living" in page, name
        assert "images/2026-10-02-hero.mp4" in page, name
        tag = page[page.index("<video"):page.index(">", page.index("<video"))]
        assert "muted" in tag and "playsinline" in tag
        assert 'preload="none"' in tag
        assert "autoplay" not in tag and "loop" not in tag
    assert (built_with_living / "images" / "2026-10-02-hero.mp4").is_file()


def test_no_living_hero_without_the_clip(built_with_art):
    for name in ("day/2026-10-02.html", "index.html"):
        page = (built_with_art / name).read_text(encoding="utf-8")
        assert "data-living" not in page, name
        assert "-hero.mp4" not in page, name


def test_day_page_gallery_collects_the_days_pictures(built_with_art):
    page = (built_with_art / "day" / "2026-10-02.html").read_text(
        encoding="utf-8")
    assert "The day in pictures" in page
    for name in ("2026-10-02-hero.webp", "2026-10-02.webp",
                 "2026-10-02-2030.webp", "2026-10-02-art-1527.webp"):
        assert name in page, name
    assert "Thread study" in page


def test_index_features_the_latest_days_hero(built_with_art):
    page = (built_with_art / "index.html").read_text(encoding="utf-8")
    assert "Today’s hero" in page
    assert "2026-10-02-hero.webp" in page


def test_index_puts_the_hero_first_and_the_fit_compact(built_with_art):
    # The front page is the hero's (2026-11-30): it opens the page,
    # and Today's Fit rides beneath it in the compact card, not the
    # full feature.
    page = (built_with_art / "index.html").read_text(encoding="utf-8")
    assert page.index("Today’s hero") < page.index("feature-compact")
    assert 'class="feature"' not in page


def test_a_day_without_art_has_no_hero_or_gallery(built_with_art):
    page = (built_with_art / "day" / "2026-10-01.html").read_text(
        encoding="utf-8")
    assert "Today’s hero" not in page
    assert "The day in pictures" not in page


def test_fits_json_carries_the_art(built_with_art):
    data = json.loads((built_with_art / "fits.json").read_text(
        encoding="utf-8"))
    by_date = {f["date"]: f for f in data}
    assert by_date["2026-10-02"]["hero"]["title"] == "The Waiting Light"
    assert by_date["2026-10-02"]["hero"]["inspiration"]["line"] == NORM_LINE
    assert [a["title"] for a in by_date["2026-10-02"]["art"]] == [
        "Thread study"]
    assert by_date["2026-10-01"]["hero"] is None
    assert by_date["2026-10-01"]["art"] == []
    assert "has_image" not in by_date["2026-10-02"]["hero"]


def _site_with_remix(tmp_path, living=False):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    artdir = tmp_path / "art"
    artdir.mkdir()
    with store.connect(db) as conn:
        store.add_outfit(conn, entry("2026-10-02", "Dense fog"))
    for name in ("2026-10-02.webp", "2026-10-02-hero.webp",
                 "2026-10-02-hero-2.webp"):
        (images / name).write_bytes(b"RIFF")
    (artdir / "2026-10-02-hero.json").write_text(json.dumps({
        "date": "2026-10-02", "kind": "hero",
        "file": "2026-10-02-hero.webp", "title": "The Waiting Light",
        "note": "Morning fog.",
        "inspiration": {"source_date": "2026-10-01", "line": NORM_LINE,
                        "url": "https://example.com/pages/2026-10-01.html"},
    }), encoding="utf-8")
    (artdir / "2026-10-02-hero-2.json").write_text(json.dumps({
        "date": "2026-10-02", "kind": "remix", "number": 2,
        "file": "2026-10-02-hero-2.webp", "title": "The Waiting Light II",
        "note": "The fog lifted; the light stopped waiting.",
        "inspiration": None,
    }), encoding="utf-8")
    if living:
        (images / "2026-10-02-hero-2.mp4").write_bytes(b"\x00\x00\x00\x18ftyp")
    out = tmp_path / "_site"
    site.build(db, out, images=images, art_dir=artdir)
    return out


@pytest.fixture()
def built_with_remix(tmp_path):
    return _site_with_remix(tmp_path)


@pytest.fixture()
def built_with_living_remix(tmp_path):
    return _site_with_remix(tmp_path, living=True)


def test_a_remix_with_a_clip_is_a_living_painting(built_with_living_remix):
    # The living treatment follows the clip, not the kind: a remix
    # with a sibling .mp4 gets it, the morning hero without one
    # stays a still.
    page = (built_with_living_remix / "day" / "2026-10-02.html").read_text(
        encoding="utf-8")
    hero_at = page.index("Today’s hero")
    gallery_at = page.index("The day in pictures")
    featured = page[hero_at:gallery_at]
    assert "images/2026-10-02-hero-2.mp4" in featured
    assert "2026-10-02-hero.mp4" not in featured
    assert featured.count("data-living-video") == 1
    assert (built_with_living_remix / "images"
            / "2026-10-02-hero-2.mp4").is_file()


def test_the_hero_section_features_the_latest_remix(built_with_remix):
    page = (built_with_remix / "day" / "2026-10-02.html").read_text(
        encoding="utf-8")
    hero_at = page.index("Today’s hero")
    gallery_at = page.index("The day in pictures")
    featured = page[hero_at:gallery_at]
    assert "2026-10-02-hero-2.webp" in featured
    assert "The Waiting Light II" in featured
    # No defensive note explaining the remix (clean-copy rung 3):
    # the picture and its own note carry it.
    assert "remix of the morning’s hero" not in featured
    assert "The fog lifted; the light stopped waiting." in featured
    assert NORM_LINE in featured  # the original's line is still credited


def test_the_hero_section_is_a_slideshow_of_every_version(built_with_remix):
    page = (built_with_remix / "day" / "2026-10-02.html").read_text(
        encoding="utf-8")
    hero_at = page.index("Today’s hero")
    gallery_at = page.index("The day in pictures")
    featured = page[hero_at:gallery_at]
    # Both versions appear at full hero size, original first, and
    # the show opens on the latest (the day's current hero).
    assert featured.count("hero-slide") == 2
    assert featured.index("2026-10-02-hero.webp") < \
        featured.index("2026-10-02-hero-2.webp")
    assert 'data-hero-start="1"' in featured
    assert "data-hero-prev" in featured
    assert "data-hero-next" in featured
    assert "1 of 2" in featured
    # Each slide carries its own note.
    assert "Morning fog." in featured


def test_gallery_thumbnails_link_to_the_full_size_image(built_with_remix):
    page = (built_with_remix / "day" / "2026-10-02.html").read_text(
        encoding="utf-8")
    gallery = page[page.index("The day in pictures"):]
    assert '<a href="../images/2026-10-02-hero.webp">' in gallery
    assert '<a href="../images/2026-10-02-hero-2.webp">' in gallery


def test_the_gallery_keeps_every_hero_version(built_with_remix):
    page = (built_with_remix / "day" / "2026-10-02.html").read_text(
        encoding="utf-8")
    gallery = page[page.index("The day in pictures"):]
    assert "2026-10-02-hero.webp" in gallery
    assert "2026-10-02-hero-2.webp" in gallery
    assert gallery.index("2026-10-02-hero.webp") < \
        gallery.index("2026-10-02-hero-2.webp")


def test_fits_json_carries_the_remixes(built_with_remix):
    data = json.loads((built_with_remix / "fits.json").read_text(
        encoding="utf-8"))
    (fit,) = data
    assert fit["hero"]["title"] == "The Waiting Light"
    assert [r["title"] for r in fit["remixes"]] == ["The Waiting Light II"]
    assert "has_image" not in fit["remixes"][0]


def test_a_malformed_sidecar_never_breaks_the_build(tmp_path):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    artdir = tmp_path / "art"
    artdir.mkdir()
    (artdir / "broken.json").write_text("{not json", encoding="utf-8")
    with store.connect(db) as conn:
        store.add_outfit(conn, entry("2026-10-02", "Partly sunny"))
    out = tmp_path / "_site"
    site.build(db, out, images=images, art_dir=artdir)
    page = (out / "day" / "2026-10-02.html").read_text(encoding="utf-8")
    assert "Today’s hero" not in page


# ---------- The Everhalls special page ----------

@pytest.fixture()
def built_with_everhalls(tmp_path):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    with store.connect(db) as conn:
        store.add_outfit(conn, entry(site.EVERHALLS_DATE, "Partly sunny"))
    for name in site.EVERHALLS_FILES:
        (images / name).write_bytes(b"RIFF")
    (images / f"{site.EVERHALLS_DATE}.webp").write_bytes(b"RIFF")
    out = tmp_path / "_site"
    site.build(db, out, images=images)
    return out


def test_everhalls_page_carries_every_scene_and_the_source(built_with_everhalls):
    page = (built_with_everhalls / "everhalls.html").read_text(encoding="utf-8")
    for name in site.EVERHALLS_FILES:
        assert name in page
    for _, title, _ in site.EVERHALLS_SCENES:
        assert title in page
    assert site.EVERHALLS_SOURCE in page
    assert "GLUMLOT" in page


def test_everhalls_is_linked_from_its_day_and_from_today(built_with_everhalls):
    day = (built_with_everhalls / "day" / f"{site.EVERHALLS_DATE}.html").read_text(
        encoding="utf-8")
    assert "../everhalls.html" in day
    index = (built_with_everhalls / "index.html").read_text(encoding="utf-8")
    assert 'href="everhalls.html"' in index


def test_no_everhalls_page_without_its_images(built):
    assert not (built / "everhalls.html").exists()
    day = (built / "day" / "2026-10-02.html").read_text(encoding="utf-8")
    assert "everhalls.html" not in day


# ---------- The Aqua Splash special page ----------

@pytest.fixture()
def built_with_aqua(tmp_path):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    with store.connect(db) as conn:
        store.add_outfit(conn, entry(site.AQUA_DATE, "Partly sunny"))
    for name in site.AQUA_FILES:
        (images / name).write_bytes(b"RIFF")
    (images / f"{site.AQUA_DATE}.webp").write_bytes(b"RIFF")
    out = tmp_path / "_site"
    site.build(db, out, images=images)
    return out


def test_aqua_page_carries_every_scene_and_the_source(built_with_aqua):
    page = (built_with_aqua / "aqua-splash.html").read_text(encoding="utf-8")
    for name in site.AQUA_FILES:
        assert name in page
    for _, title, _ in site.AQUA_SCENES:
        assert title in page
    assert site.AQUA_SOURCE in page
    assert "PANTONE 14-4812" in page
    assert "aqua.js" in page
    assert "data-aqua-canvas" in page


def test_aqua_is_linked_from_its_day_and_from_today(built_with_aqua):
    day = (built_with_aqua / "day" / f"{site.AQUA_DATE}.html").read_text(
        encoding="utf-8")
    assert "../aqua-splash.html" in day
    index = (built_with_aqua / "index.html").read_text(encoding="utf-8")
    assert 'href="aqua-splash.html"' in index


def test_no_aqua_page_without_its_images(built):
    assert not (built / "aqua-splash.html").exists()
    day = (built / "day" / "2026-10-02.html").read_text(encoding="utf-8")
    assert "aqua-splash.html" not in day


# ---------- The Unmaking special page ----------

@pytest.fixture()
def built_with_unmaking(tmp_path):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    with store.connect(db) as conn:
        store.add_outfit(conn, entry(site.UNMAKING_DATE, "Partly sunny"))
    for name in site.UNMAKING_FILES:
        (images / name).write_bytes(b"RIFF")
    (images / f"{site.UNMAKING_DATE}.webp").write_bytes(b"RIFF")
    out = tmp_path / "_site"
    site.build(db, out, images=images)
    return out


def test_unmaking_page_carries_every_scene_source_and_dialogue(built_with_unmaking):
    page = (built_with_unmaking / "unmaking.html").read_text(encoding="utf-8")
    for name in site.UNMAKING_FILES:
        assert name in page
    for _, title, _ in site.UNMAKING_SCENES:
        assert title in page
    assert site.UNMAKING_SOURCE in page
    assert "GLUMLOT" in page
    for line in ("Ascend or descend. You must decide.",
                 "Is it cold up there?",
                 "Only for a moment.",
                 "Then, I shall ascend."):
        assert line in page


def test_unmaking_is_linked_from_its_day_and_from_today(built_with_unmaking):
    day = (built_with_unmaking / "day" / f"{site.UNMAKING_DATE}.html").read_text(
        encoding="utf-8")
    assert "../unmaking.html" in day
    index = (built_with_unmaking / "index.html").read_text(encoding="utf-8")
    assert 'href="unmaking.html"' in index


def test_no_unmaking_page_without_its_images(built):
    assert not (built / "unmaking.html").exists()
    day = (built / "day" / "2026-10-02.html").read_text(encoding="utf-8")
    assert "unmaking.html" not in day


# ---------- The Between Stations special page ----------

@pytest.fixture()
def built_with_stations(tmp_path):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    with store.connect(db) as conn:
        store.add_outfit(conn, entry(site.STATIONS_DATE, "Partly sunny"))
    for name in site.STATIONS_FILES:
        (images / name).write_bytes(b"RIFF")
    (images / f"{site.STATIONS_DATE}.webp").write_bytes(b"RIFF")
    out = tmp_path / "_site"
    site.build(db, out, images=images)
    return out


def test_stations_page_carries_every_still_and_the_score(built_with_stations):
    page = (built_with_stations / "between-stations.html").read_text(
        encoding="utf-8")
    for name in site.STATIONS_FILES:
        assert name in page
    for _, title, _ in site.STATIONS_SCENES:
        assert title in page
    assert site.STATIONS_SOURCE in page
    assert "stations.js" in page
    assert "data-stations-canvas" in page
    assert "data-stations-trail" in page


def test_stations_is_linked_from_its_day_and_from_today(built_with_stations):
    day = (built_with_stations / "day" / f"{site.STATIONS_DATE}.html").read_text(
        encoding="utf-8")
    assert "../between-stations.html" in day
    index = (built_with_stations / "index.html").read_text(encoding="utf-8")
    assert 'href="between-stations.html"' in index


def test_no_stations_page_without_its_images(built):
    assert not (built / "between-stations.html").exists()
    day = (built / "day" / "2026-10-02.html").read_text(encoding="utf-8")
    assert "between-stations.html" not in day


# ---------- The Settling Grain special page ----------

@pytest.fixture()
def built_with_grain(tmp_path):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    with store.connect(db) as conn:
        store.add_outfit(conn, entry(site.GRAIN_DATE, "Partly sunny"))
    for name in site.GRAIN_FILES:
        (images / name).write_bytes(b"RIFF")
    (images / f"{site.GRAIN_DATE}.webp").write_bytes(b"RIFF")
    out = tmp_path / "_site"
    site.build(db, out, images=images)
    return out


def test_grain_page_carries_every_still_and_the_score(built_with_grain):
    page = (built_with_grain / "settling-grain.html").read_text(
        encoding="utf-8")
    for name in site.GRAIN_FILES:
        assert name in page
    for _, title, _ in site.GRAIN_SCENES:
        assert title in page
    assert site.GRAIN_SOURCE in page
    assert "grain.js" in page
    assert "data-grain-canvas" in page
    assert "gr-blend" in page
    # sound is a button, off until clicked — never autoplayed
    assert "data-grain-sound" in page
    assert ">Sound</button>" in page
    # the piece is symbolic now: signs, not portraits
    assert "A soft square. A dome, an antenna." in page
    assert "they are signs" in page
    assert "come apart into grain" in page
    assert "Two signs in the light." in page
    assert "Bead eyes" not in page
    assert "from behind" not in page


def test_grain_is_linked_from_its_day_and_from_today(built_with_grain):
    day = (built_with_grain / "day" / f"{site.GRAIN_DATE}.html").read_text(
        encoding="utf-8")
    assert "../settling-grain.html" in day
    index = (built_with_grain / "index.html").read_text(encoding="utf-8")
    assert 'href="settling-grain.html"' in index


def test_no_grain_page_without_its_images(built):
    assert not (built / "settling-grain.html").exists()
    day = (built / "day" / "2026-10-02.html").read_text(encoding="utf-8")
    assert "settling-grain.html" not in day


# ---------- Specials: the registry and the shelf ----------

def test_registry_entries_carry_their_scenes_and_card():
    for sp in site.SPECIALS:
        assert sp["card_image"] in sp["files"]
        for name, _, _ in sp["scenes"]:
            assert name in sp["files"]
        assert sp["page"].endswith(".html")


@pytest.fixture()
def built_with_both_specials(tmp_path):
    db = tmp_path / "wardrobe.db"
    images = tmp_path / "images"
    images.mkdir()
    special_dates = sorted({sp["date"] for sp in site.SPECIALS})
    with store.connect(db) as conn:
        for d in special_dates:
            store.add_outfit(conn, entry(d, "Partly sunny"))
    for sp in site.SPECIALS:
        for name in sp["files"]:
            (images / name).write_bytes(b"RIFF")
    for d in special_dates:
        (images / f"{d}.webp").write_bytes(b"RIFF")
    out = tmp_path / "_site"
    site.build(db, out, images=images)
    return out


def test_shelf_collects_every_special_newest_first(built_with_both_specials):
    shelf = (built_with_both_specials / "specials.html").read_text(
        encoding="utf-8")
    for n, sp in enumerate(site.SPECIALS, 1):
        assert f"Special No. {n}" in shelf
        assert sp["title"] in shelf
        assert f'href="{sp["page"]}"' in shelf
        assert f'href="day/{sp["date"]}.html"' in shelf
    # Same date: the later special (No. 2) shelves above No. 1.
    assert shelf.index("Special No. 2") < shelf.index("Special No. 1")


def test_shelf_is_empty_but_present_without_special_images(built):
    shelf = (built / "specials.html").read_text(encoding="utf-8")
    assert "Nothing on the shelf yet." in shelf
    for sp in site.SPECIALS:
        assert sp["title"] not in shelf


def test_special_pages_point_back_at_their_day(built_with_both_specials):
    for sp in site.SPECIALS:
        page = (built_with_both_specials / sp["page"]).read_text(
            encoding="utf-8")
        assert f'href="day/{sp["date"]}.html"' in page


def test_tabs_name_home_and_specials(built):
    index = (built / "index.html").read_text(encoding="utf-8")
    assert ">Home</a>" in index
    assert ">Today</a>" not in index
    assert 'href="specials.html"' in index
    shelf = (built / "specials.html").read_text(encoding="utf-8")
    assert 'class="tab is-active" href="specials.html"' in shelf
