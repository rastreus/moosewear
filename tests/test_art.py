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


# ---------- prompt composers: no antlers, no text (2026-11-29) ----------

SPEC = "a round cream plush body, no ears, no antlers"


def test_hero_prompt_carries_spec_and_hard_rules():
    prompt = art.hero_prompt(SPEC, "Rain over a shuttered storefront.",
                             "a copper oilskin cape coat")
    assert SPEC in prompt
    assert "copper oilskin cape coat" in prompt
    assert "Rain over a shuttered storefront." in prompt
    assert "No ears, no antlers" in prompt
    assert "No text, no words" in prompt
    assert "street signs" in prompt  # the ban reaches the background
    # The scene is the subject (2026-11-30): wide 16:9 landscape,
    # and the wearer small inside it, off-centre, in its light.
    assert "16:9" in prompt
    assert "one sixth of the frame's height" in prompt
    assert "off-centre" in prompt
    assert "the scene is the subject" in prompt
    assert prompt == art.hero_prompt(SPEC, "Rain over a shuttered "
                                           "storefront.",
                                     "a copper oilskin cape coat")


def test_remix_prompt_carries_spec_and_hard_rules():
    prompt = art.remix_prompt(SPEC, "Showers arriving at 62F.",
                              "a fair-isle sweater, no cape coat")
    assert SPEC in prompt
    assert "fair-isle sweater" in prompt
    assert "No ears, no antlers" in prompt
    assert "No text, no words" in prompt
    assert "16:9" in prompt  # remixes share the hero's wide framing
    assert "one sixth of the frame's height" in prompt


def test_cli_hero_prompt_uses_the_repo_anchor(capsys):
    assert cli.main(["art", "hero-prompt", "--scene", "Fog and rain.",
                     "--outfit", "a plaid scarf"]) == 0
    out = capsys.readouterr().out
    assert "no antlers" in out
    assert "No text, no words" in out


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


# ---------- remixes: the hero, reimagined for a changed outfit ----------

def remix_meta(**over):
    meta = {"date": "2026-10-02", "kind": "remix", "number": 2,
            "file": "2026-10-02-hero-2.webp",
            "title": "The Waiting Light II", "note": "The fog lifted.",
            "inspiration": None}
    meta.update(over)
    return meta


def test_roman_numerals_for_remix_titles():
    assert art.roman(2) == "II"
    assert art.roman(3) == "III"
    assert art.roman(4) == "IV"
    assert art.roman(9) == "IX"
    assert art.roman(14) == "XIV"
    assert art.roman(0) is None
    assert art.roman(40) is None


def test_stem_for_a_remix():
    assert art.stem_for("2026-10-02", "remix", number=2) == "2026-10-02-hero-2"
    assert art.stem_for("2026-10-02", "remix", number=1) is None
    assert art.stem_for("2026-10-02", "remix") is None


def test_next_remix_needs_a_hero_and_counts_versions(tmp_path):
    assert art.next_remix(tmp_path, "2026-10-02") is None
    art.record_art(tmp_path, hero_meta())
    assert art.next_remix(tmp_path, "2026-10-02") == {
        "number": 2, "title": "The Waiting Light II",
        "file": "2026-10-02-hero-2.webp"}
    art.record_art(tmp_path, remix_meta())
    assert art.next_remix(tmp_path, "2026-10-02")["number"] == 3
    assert art.next_remix(tmp_path, "2026-10-02")["title"] == \
        "The Waiting Light III"


def test_a_remix_must_answer_a_hero_in_sequence_with_its_title(tmp_path):
    with pytest.raises(ValueError):
        art.record_art(tmp_path, remix_meta())  # no hero yet
    art.record_art(tmp_path, hero_meta())
    with pytest.raises(ValueError):
        art.record_art(tmp_path, remix_meta(number=3,
                                            file="2026-10-02-hero-3.webp",
                                            title="The Waiting Light III"))
    with pytest.raises(ValueError):
        art.record_art(tmp_path, remix_meta(title="A Free-Chosen Title"))
    assert art.record_art(tmp_path, remix_meta()) == "recorded"
    assert art.record_art(tmp_path, remix_meta()) == "unchanged"
    with pytest.raises(art.ArtConflict):
        art.record_art(tmp_path, remix_meta(note="Rewritten history."))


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


def test_cli_next_remix_and_recording_a_remix(art_dirs, capsys):
    art_dir, images = art_dirs
    assert cli.main(["art", "next-remix", "--art-dir", str(art_dir),
                     "--date", "2026-10-02"]) == 3
    assert record_hero(art_dir, images) == 0
    capsys.readouterr()
    assert cli.main(["art", "next-remix", "--art-dir", str(art_dir),
                     "--date", "2026-10-02"]) == 0
    nxt = json.loads(capsys.readouterr().out)
    assert nxt == {"number": 2, "title": "The Waiting Light II",
                   "file": "2026-10-02-hero-2.webp"}
    (images / "2026-10-02-hero-2.webp").write_bytes(b"RIFF")
    assert cli.main(["art", "record", "--art-dir", str(art_dir),
                     "--images-dir", str(images),
                     "--date", "2026-10-02", "--kind", "remix",
                     "--number", "2", "--title", nxt["title"],
                     "--note", "The fog lifted."]) == 0
    metas, problems = art.load_art(art_dir)
    assert problems == []
    assert [m["kind"] for m in metas] == ["hero", "remix"]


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
