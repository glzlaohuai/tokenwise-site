#!/usr/bin/env python3
"""Check published HTML, metadata, locale navigation, links and sitemap."""

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
ORIGIN = "https://tokenwise.hiimobapps.cn"


class Document(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.elements = []
        self.text = []
        self.title = ""
        self.schemas = []
        self.capture = None
        self.parts = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.elements.append((tag, attrs))
        if tag == "title" or (tag == "script" and attrs.get("type") == "application/ld+json"):
            self.capture = tag
            self.parts = []

    def handle_data(self, data):
        self.text.append(data)
        if self.capture:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if self.capture == tag:
            if tag == "script":
                self.schemas.append(json.loads("".join(self.parts)))
            else:
                self.title = "".join(self.parts)
            self.capture = None

    def select(self, tag, **attributes):
        return [attrs for name, attrs in self.elements if name == tag and all(attrs.get(key) == value for key, value in attributes.items())]

    def meta(self, key):
        matches = self.select("meta", **({"property": key} if key.startswith("og:") else {"name": key}))
        assert len(matches) == 1, f"Expected one {key} meta tag"
        return matches[0]["content"]


def main():
    sitemap = ET.parse(ROOT / "sitemap.xml")
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
    entries = sitemap.findall("sm:url", ns)
    urls = {entry.findtext("sm:loc", namespaces=ns) for entry in entries}
    assert len(entries) == len(urls) == 6, "Sitemap must include six unique public pages"
    assert ORIGIN + "/sitemap.xml" in (ROOT / "robots.txt").read_text()
    documents = {}
    titles = set()
    descriptions = set()
    for url in sorted(urls):
        route = urlsplit(url).path
        filename = route.lstrip("/") + ("index.html" if route.endswith("/") else "")
        source = (ROOT / filename).read_text()
        doc = Document(source)
        documents[url] = doc
        assert url.startswith(ORIGIN + "/"), url
        assert not re.search(r"\bfree\b|免费|免費", source, re.I), filename
        assert "{{" not in source and "data-lang-block" not in source, filename
        language = "zh-CN" if route.startswith("/zh/") else "en"
        assert doc.select("html")[0]["lang"] == language, filename
        assert len(doc.select("h1")) == len(doc.select("main")) == 1, filename
        assert doc.select("link", rel="canonical") == [{"rel": "canonical", "href": url}], filename
        assert doc.meta("og:url") == url, filename
        assert doc.meta("og:title") == doc.meta("twitter:title") == doc.title, filename
        description = doc.meta("description")
        assert doc.meta("og:description") == doc.meta("twitter:description") == description, filename
        assert doc.title and doc.title not in titles, filename
        assert description and description not in descriptions, filename
        titles.add(doc.title)
        descriptions.add(description)
        assert "noindex" not in doc.meta("robots"), filename
        assert doc.meta("twitter:card") == "summary_large_image", filename
        assert doc.meta("og:image").startswith(ORIGIN + "/assets/"), filename
        assert doc.meta("og:image:alt") and doc.meta("twitter:image:alt"), filename
        alternate = {link["hreflang"]: link["href"] for link in doc.select("link", rel="alternate")}
        assert set(alternate) == {"en", "zh-CN", "x-default"}, filename
        assert alternate[language] == url and alternate["x-default"] == alternate["en"], filename
        switches = [attrs for attrs in doc.select("a") if "data-set-lang" in attrs]
        assert len(switches) == 2 and sum("aria-current" in attrs for attrs in switches) == 1, filename
        for link in switches:
            assert urljoin(url, link["href"]) == alternate[link["hreflang"]], filename
        assert len(doc.schemas) == 1, filename
        graph = doc.schemas[0]["@graph"]
        webpage = next(item for item in graph if item["@type"] in ("WebPage", "FAQPage"))
        assert webpage["url"] == url and webpage["inLanguage"] == language, filename
        if route.endswith("support.html"):
            assert webpage["@type"] == "FAQPage" and len(webpage["mainEntity"]) == 5, filename
            text = " ".join("".join(doc.text).split())
            for question in webpage["mainEntity"]:
                assert question["name"] in text and question["acceptedAnswer"]["text"] in text, filename
        if route.endswith("/"):
            app = next(item for item in graph if item["@type"] == "SoftwareApplication")
            assert app["operatingSystem"] == "macOS" and "id6791952329" in app["downloadUrl"], filename
            assert "offers" not in app and "aggregateRating" not in app, filename
        for tag, attrs in doc.elements:
            for attribute in ("href", "src"):
                target = attrs.get(attribute)
                if not target:
                    continue
                resolved = urlsplit(urljoin(url, target))
                if resolved.netloc != urlsplit(ORIGIN).netloc or resolved.scheme not in ("http", "https"):
                    continue
                relative = unquote(resolved.path).lstrip("/")
                local = ROOT / relative
                if not relative or resolved.path.endswith("/"):
                    local /= "index.html"
                assert local.is_file(), f"Broken {tag} {attribute} in {filename}: {target}"
                if tag == "a" and attrs.get("hreflang") is None and resolved.path.endswith((".html", "/")):
                    assert resolved.path.startswith("/zh/") == route.startswith("/zh/"), f"Navigation loses locale: {filename} -> {target}"
    for entry in entries:
        url = entry.findtext("sm:loc", namespaces=ns)
        alternate = {link.attrib["hreflang"]: link.attrib["href"] for link in entry.findall("x:link", ns)}
        doc_alternate = {link["hreflang"]: link["href"] for link in documents[url].select("link", rel="alternate")}
        assert alternate == doc_alternate, url
        for language, target in alternate.items():
            assert target in urls, target
            reciprocal = {link["hreflang"]: link["href"] for link in documents[target].select("link", rel="alternate")}
            assert reciprocal == alternate, f"Missing reciprocal hreflang: {url} -> {target}"
    share = Document((ROOT / "share/index.html").read_text())
    assert share.meta("robots") == "noindex, follow"
    assert ORIGIN + "/share/" not in urls
    assert "Disallow: /share" not in (ROOT / "robots.txt").read_text(), "Crawlers must be able to read noindex"
    print("Passed: six localized pages, metadata, structured data, local links, hreflang, sitemap and share noindex.")


if __name__ == "__main__":
    main()
