"""Release notes from a PR description (scripts/release_notes.py, run by CD)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import release_notes as rn  # noqa: E402  pylint: disable=wrong-import-position,import-error

BODY = """<!-- template comment -->
### summary
ru: Москва снова строится.
en: Moscow works again.

### new
- ru: 
  en: 

### fixed
- ru: «Москва — это регион» — теперь город.
  en: "Moscow is a region" — a city again.
- ru: Еда при «Видах» — без «Еды» нет ресторанов.
  en: Food with Views — no restaurants without Food.
"""


def test_body_is_parsed_into_sections():
    notes = rn.parse_body(BODY)
    assert notes["summary"] == {"ru": "Москва снова строится.", "en": "Moscow works again."}
    assert notes["new"] == []                      # empty template lines are skipped
    assert len(notes["fixed"]) == 2 and notes["fixed"][1]["en"].startswith("Food with Views")


def test_title_split_ignores_dash_inside_quotes():
    assert rn.split_title("«Москва — это регион» — теперь город.") == ("«Москва — это регион»",
                                                                        "теперь город.")
    assert rn.split_title("Just a title") == ("Just a title", "")


def test_version_bump_rules():
    fixes = rn.parse_body(BODY)
    assert rn.next_version("v0.3.0", [], fixes) == ("0.3.1", "patch")
    feature = rn.parse_body("### new\n- ru: Карты — офлайн\n  en: Maps — offline\n")
    assert rn.next_version("v0.3.1", [], feature) == ("0.4.0", "minor")
    assert rn.next_version("v0.4.0", ["major"], fixes) == ("1.0.0", "major")


def test_markdown_in_both_languages():
    notes = rn.parse_body(BODY)
    info = {"version": "0.3.1", "kind": "patch", "date": "06.12.2026", "pr": 4,
            "pr_title": "Fix", "image_tag": "sha-1234567", "chart": "0.1.1"}
    ru, en = rn.markdown(info, notes, "ru"), rn.markdown(info, notes, "en")
    assert "BUG-01 «Москва — это регион»" in ru and "Исправленные ошибки" in ru
    assert "### Bug fixes" in en and "sha-1234567" in en


def test_missing_language_falls_back_to_the_other():
    assert rn.pick({"en": "Only English"}, "ru") == "Only English"
