"""Tests for the day's art: sidecars, slot semantics, Norm's line."""

import json

import pytest

from wardrobe import art, cli

LINE = "Nothing is finished — and the light waits anyway."
PAGE = f"""<!DOCTYPE html><html><head>
<meta property="og:description" content="og fallback line">
</head><body>
<section class="sentiment">
    {LINE}
</section>
</body></html>"""
OG_ONLY_PAGE = """<!DOCTYPE html><html><head>
<meta property="og:description" content="Only in the meta &amp; tags">
</head><body><p>No sentiment section here.</p></body></html>"""
BARE_PAGE = "<html><body><p>Nothing to quote.</p></body></html>"


def hero_meta(**over):
    meta = {"date": "2026-10-02", "kind": "hero",
            "file": "2026-10-02-hero.webp", "title": "The Waiting Light",
            "note": "", "inspiration": None}
    meta.update(over)
    return meta


# ---------- naming & validation ----------

def test_stem_for_names_each_kind():
    assert art.stem_for("2026-10-02", "hero") == "2026-10-02-hero"
    assert art.stem_for("2026-10-02", "art", "14:05") == "2026-10-02-art-1405"
    assert art.stem_for("2026-10-02", "art") is None
    assert art.stem_for("2026-10-02", "art", "24:05") is None
    assert art.stem_for("02-10-2026", "hero") is None
    assert art.stem_for("2026-10-02", "poster") is None


def test_validate_accepts_a_well_formed_hero():
    meta = hero_meta(inspiration={
        "source_date": "2026-10-01", "line": LINE,
        "url": "https://example.com/pages/2026-10-01.html"})
    assert art.validate(meta) == []


def test_validate_rejects_wrong_file_missing_title_bad_inspiration():
    assert art.validate(hero_meta(file="2026-10-02.webp"))
    assert art.validate(hero_meta(title="  "))
    assert art.validate(hero_meta(inspiration={"source_date": "Oct 1"}))
    assert art.validate(hero_meta(inspiration="a line, not an object"))


# ---------- recording: the slot semantics ----------

def test_record_then_identical_is_a_noop_and_different_is_refused(tmp_path):
    assert art.record_art(tmp_path, hero_meta()) == "recorded"
    assert art.record_art(tmp_path, hero_meta()) == "unchanged"
    with pytest.raises(art.ArtConflict):
        art.record_art(tmp_path, hero_meta(title="A Different Title"))


def test_record_rejects_malformed_metadata(tmp_path):
    with pytest.raises(ValueError):
        art.record_art(tmp_path, hero_meta(file="nope.webp"))


def test_load_art_orders_hero_before_pieces_and_skips_bad_sidecars(tmp_path):
    art.record_art(tmp_path, {"date": "2026-10-02", "kind": "art",
                              "time": "15:27",
                              "file": "2026-10-02-art-1527.webp",
                              "title": "Later piece", "note": "",
                              "inspiration": None})
    art.record_art(tmp_path, hero_meta())
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    metas, problems = art.load_art(tmp_path)
    assert [m["kind"] for m in metas] == ["hero", "art"]
    assert len(problems) == 1


# ---------- extracting Norm's line ----------

def test_extract_line_prefers_the_sentiment_section():
    assert art.extract_line(PAGE) == LINE


def test_extract_line_falls_back_to_og_description():
    assert art.extract_line(OG_ONLY_PAGE) == "Only in the meta & tags"


def test_extract_line_is_none_without_a_line():
    assert art.extract_line(BARE_PAGE) is None
    assert art.extract_line("") is None
    assert art.extract_line(None) is None


# ---------- the walk back: robustness when a day is missing ----------

def fetch_from(pages):
    def fetch(url):
        day = url.rsplit("/", 1)[-1].removesuffix(".html")
        if day in pages:
            return 200, pages[day]
        return 404, ""
    return fetch


def test_inspiration_comes_from_the_previous_day():
    fetch = fetch_from({"2026-10-01": PAGE})
    found = art.find_inspiration(fetch, "2026-10-02")
    assert found == {"source_date": "2026-10-01", "line": LINE,
                     "url": art.page_url("2026-10-01")}


def test_inspiration_walks_back_past_missing_and_lineless_days():
    fetch = fetch_from({"2026-09-30": PAGE, "2026-10-01": BARE_PAGE})
    found = art.find_inspiration(fetch, "2026-10-02")
    assert found["source_date"] == "2026-09-30"


def test_inspiration_survives_a_fetch_that_raises():
    def fetch(url):
        if "2026-10-01" in url:
            raise OSError("network down")
        if "2026-09-30" in url:
            return 200, PAGE
        return 404, ""
    found = art.find_inspiration(fetch, "2026-10-02")
    assert found["source_date"] == "2026-09-30"


def test_inspiration_is_none_when_no_entry_in_reach_has_a_line():
    fetch = fetch_from({"2026-10-01": BARE_PAGE})
    assert art.find_inspiration(fetch, "2026-10-02", max_back=3) is None


# ---------- the CLI ----------

@pytest.fixture()
def art_dirs(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    (images / "2026-10-02-hero.webp").write_bytes(b"RIFF")
    return tmp_path / "art", images


def record_hero(art_dir, images, title="The Waiting Light"):
    return cli.main(["art", "record", "--art-dir", str(art_dir),
                     "--images-dir", str(images),
                     "--date", "2026-10-02", "--kind", "hero",
                     "--title", title,
                     "--inspired-date", "2026-10-01",
                     "--inspired-line", LINE,
                     "--inspired-url",
                     "https://example.com/pages/2026-10-01.html"])


def test_cli_records_a_hero_and_rerecording_is_idempotent(art_dirs):
    art_dir, images = art_dirs
    assert record_hero(art_dir, images) == 0
    assert record_hero(art_dir, images) == 0
    metas, problems = art.load_art(art_dir)
    assert problems == []
    assert metas[0]["inspiration"]["line"] == LINE


def test_cli_refuses_a_different_hero_for_the_same_day(art_dirs):
    art_dir, images = art_dirs
    assert record_hero(art_dir, images) == 0
    assert record_hero(art_dir, images, title="Another Title") == 3


def test_cli_refuses_art_without_its_image(art_dirs):
    art_dir, images = art_dirs
    assert cli.main(["art", "record", "--art-dir", str(art_dir),
                     "--images-dir", str(images),
                     "--date", "2026-10-03", "--kind", "hero",
                     "--title", "No picture exists"]) == 3


def test_cli_refuses_partial_inspiration(art_dirs):
    art_dir, images = art_dirs
    assert cli.main(["art", "record", "--art-dir", str(art_dir),
                     "--images-dir", str(images),
                     "--date", "2026-10-02", "--kind", "hero",
                     "--title", "Half-inspired",
                     "--inspired-line", LINE]) == 3


def test_cli_norm_line_prints_json_and_exits_3_when_none(
        monkeypatch, capsys):
    pages = {"2026-10-01": (200, PAGE)}
    monkeypatch.setattr(
        art, "fetch_page",
        lambda url: pages.get(url.rsplit("/", 1)[-1].removesuffix(".html"),
                              (404, "")))
    assert cli.main(["art", "norm-line", "--date", "2026-10-02"]) == 0
    assert json.loads(capsys.readouterr().out)["line"] == LINE
    assert cli.main(["art", "norm-line", "--date", "2026-12-25"]) == 3
