"""Every page a client can see reads as plain words: no name of a kind of entry, no `true`, `false`,
or `null`, no JSON, and no fingerprint or commit hash is outside the control that holds the
technical detail, which is closed at first.

`SDS_PAGES_FOLDER` names a folder to write the pages to, as HTML files with an index
(`docs/operations/client-pages.md`)."""

import os
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path

import pytest

from sds.record.bodies import KINDS, MEMBER_KINDS

FOLDER = "SDS_PAGES_FOLDER"
KIND_NAMES = "|".join(kind.__name__ for kind in (*KINDS, *MEMBER_KINDS))
NEVER_SHOWN = {
    "a kind of entry's name": re.compile(rf"\b({KIND_NAMES})\b"),
    "a bare true, false, or null": re.compile(r"\b(true|false|null|None type)\b"),
    "JSON": re.compile(r'\{\s*"|\[\s*"|\[\s*\[|\{\}|\[\]|"\s*:'),
    "a fingerprint or a commit hash": re.compile(r"sha256|\b[0-9a-f]{40,}\b"),
}


class PlainView(HTMLParser):
    """A page's text outside each closed control, and whether a control starts open."""

    def __init__(self, page):
        super().__init__()
        self.depth, self.texts, self.opened, self.controls = 0, [], False, 0
        self.feed(page)
        self.text = " ".join(" ".join(self.texts).split())

    def handle_starttag(self, tag, attrs):
        if tag == "details":
            self.depth += 1
            self.controls += 1
            self.opened = self.opened or "open" in dict(attrs)

    def handle_endtag(self, tag):
        if tag == "details":
            self.depth -= 1

    def handle_data(self, data):
        if self.depth == 0:
            self.texts.append(data)


def written_to(folder, pages):
    """Each page as a file, and an index that links them."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, page in pages.items():
        (folder / f"{name}.html").write_text(page, encoding="utf-8")
    links = "".join(f'<li><a href="{name}.html">{escape(name)}</a></li>' for name in sorted(pages))
    index = f'<!doctype html><meta charset="utf-8"><title>Pages</title><ul>{links}</ul>'
    (folder / "index.html").write_text(index, encoding="utf-8")


def test_every_page_is_written_and_reads_as_plain_words(pages, tmp_path):
    folder = Path(os.environ.get(FOLDER) or tmp_path / "pages")
    written_to(folder, pages)
    assert {f"{name}.html" for name in pages} <= {each.name for each in folder.iterdir()}
    found = [
        (name, what, shown)
        for name, page in pages.items()
        for what, pattern in NEVER_SHOWN.items()
        for shown in pattern.findall(PlainView(page).text)
    ]
    assert found == []


def test_no_control_starts_open_and_no_page_has_a_script_or_a_style(pages):
    for name, page in pages.items():
        assert not PlainView(page).opened, name
        assert not re.search(r"<script|<style|<link| style=| on\w+=", page.lower()), name


@pytest.mark.parametrize(
    "name", ["work-at-verify", "onboarding-proposed", "work-with-every-kind-of-entry"]
)
def test_the_technical_detail_is_on_the_page_behind_its_control(pages, name):
    view = PlainView(pages[name])
    assert view.controls > 0
    assert "sha256:" in pages[name]
    assert "sha256:" not in view.text
