"""Check static portfolio contracts with Python and Node, without dependencies."""
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.path, self.tags, self.copy, self.scripts = path, [], [], []
        self.script = None
        self.script_type = None
        # (section id, destination) for each text link, for the once-per-section rule (DESIGN.md, Text link).
        self.section, self.link, self.text_links = None, None, []
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attributes):
        self.tags.append((tag, dict(attributes)))
        if tag == "section":
            self.section = dict(attributes).get("id")
        if tag == "a":
            self.link = (dict(attributes).get("href", ""), [])
        if tag == "script":
            self.script = []
            self.script_type = dict(attributes).get("type", "text/javascript")

    def handle_endtag(self, tag):
        if tag == "a" and self.link:
            href, text = self.link
            # Image enlarge buttons have no text and are exempt.
            if "".join(text).strip() and self.section:
                # Another page is one destination whatever its fragment; an in-page anchor is its own.
                destination = href if href.startswith("#") else href.partition("#")[0]
                self.text_links.append((self.section, destination))
            self.link = None
        if tag == "script":
            self.scripts.append((self.script_type, "".join(self.script)))
            self.script = None

    def handle_data(self, text):
        if self.link:
            self.link[1].append(text)
        (self.script if self.script is not None else self.copy).append(text)


root = Path(__file__).resolve().parent
pages = {path.resolve(): Page(path) for path in root.rglob("*.html")}
for path, page in pages.items():
    label = path.relative_to(root)
    ids = [attrs["id"] for _, attrs in page.tags if "id" in attrs]
    assert len(ids) == len(set(ids)), f"{label}: duplicate IDs"
    assert any(tag == "img" and attrs.get("class") == "headshot"
               and attrs.get("alt") == "Dante Martin" for tag, attrs in page.tags), f"{label}: missing identity photo"
    assert any(tag == "button" and attrs.get("id") == "theme-toggle"
               and attrs.get("type") == "button" for tag, attrs in page.tags), f"{label}: missing theme button"
    assert any(tag == "div" and attrs.get("class") == "contact"
               for tag, attrs in page.tags), f"{label}: missing contacts"
    assert not re.search(r"\b(?:click|tap) to\b", " ".join(page.copy), re.I), f"{label}: describe the action directly"
    for tag, attrs in page.tags:
        if tag != "a":
            continue
        href = attrs.get("href", "")
        if ":" in href or not href:
            continue
        target, _, fragment = href.partition("#")
        destination = (root / target.lstrip("/") if target.startswith("/") else path.parent / target) if target else path
        if destination.is_dir():
            destination /= "index.html"
        assert destination.exists(), f"{label}: missing link target {href}"
        if fragment:
            target_page = pages[destination.resolve()]
            assert any(a.get("id") == fragment for _, a in target_page.tags), f"{label}: missing anchor {href}"
    repeated = {link for link in page.text_links if page.text_links.count(link) > 1}
    assert not repeated, f"{label}: link each destination once per section: {sorted(repeated)}"
    for index, (script_type, script) in enumerate(page.scripts):
        # JSON-LD is data, and is not an executable script.
        if script_type == "application/ld+json":
            continue
        result = subprocess.run(["node", "--check"], input=script, text=True, capture_output=True)
        assert result.returncode == 0, f"{label}: inline script {index}: {result.stderr}"
print(f"Passed: {len(pages)} pages, identity controls, copy, local links, anchors, one link per destination per section, and inline JavaScript.")
