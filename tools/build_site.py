#!/usr/bin/env python3
"""Render crawlable English and Chinese pages with the Python standard library."""

import argparse
import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
ORIGIN = "https://tokenwise.hiimobapps.cn"
APP_STORE = "https://apps.apple.com/app/tokenwise-ai-usage/id6791952329?mt=12"
PAGES = {
    "index": {
        "en": (
            "TokenWise | AI Token Usage Tracker for macOS",
            "Track Claude Code, Codex, OpenCode and Gemini token usage in your macOS menu bar. Explore usage trends, review conversations and set local quota alerts.",
        ),
        "zh": (
            "TokenWise | macOS AI 编程 Token 用量统计",
            "TokenWise 在 macOS 菜单栏统计 Claude Code、Codex、OpenCode 和 Gemini 的 Token 用量，提供趋势分析、项目与模型占比、对话回看及额度预警。所有统计均在本机完成，用量与对话不上传。",
        ),
    },
    "privacy": {
        "en": (
            "TokenWise Privacy Policy | Local AI Usage Tracking",
            "Learn how TokenWise processes AI coding usage and conversations locally on your Mac, handles folder permissions and sends alerts to your configured endpoint.",
        ),
        "zh": (
            "TokenWise 隐私政策 | 本地 AI 编程用量统计与数据保护",
            "了解 TokenWise 如何在 Mac 本机读取和统计 AI 编程用量、保护对话数据、管理文件访问授权，以及向你配置的推送渠道发送额度预警。",
        ),
    },
    "support": {
        "en": (
            "TokenWise Support | Setup, Supported Tools & Quota Alerts",
            "Get help with TokenWise for macOS: supported AI coding tools, source folder permissions, first-launch setup, token quota alerts and support contact details.",
        ),
        "zh": (
            "TokenWise 支持与常见问题 | 数据源授权、用量统计与额度预警",
            "查看 TokenWise macOS 版支持的 AI 编程工具、首次使用指南、数据源目录授权、每日 Token 额度预警设置与卸载说明，或通过邮件联系支持。",
        ),
    },
}
VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
SHOT_LABELS = {
    "TokenWise detail window": "TokenWise 用量分析明细窗口",
    "TokenWise menu-bar overview": "TokenWise 菜单栏用量概览",
    "TokenWise analysis view": "TokenWise 用量趋势与占比分析",
    "TokenWise conversation viewer": "TokenWise 对话回看与 Markdown 导出",
    "TokenWise settings": "TokenWise 菜单栏与外观设置",
}


def route(page, locale):
    return ("/zh/" if locale == "zh" else "/") + ("" if page == "index" else page + ".html")


def language_switcher(page, locale):
    links = []
    for language, label, hreflang in (("en", "EN", "en"), ("zh", "中文", "zh-CN")):
        current = ' aria-current="page"' if locale == language else ""
        links.append(
            f'<a class="lang-{language}" href="{route(page, language)}" '
            f'hreflang="{hreflang}" lang="{hreflang}" data-set-lang="{language}"{current}>{label}</a>'
        )
    return '<nav class="langsw" aria-label="Language / 语言">' + "".join(links) + "</nav>"


class LocalizeHTML(HTMLParser):
    """Keep only the requested language, including in the delivered source HTML."""

    def __init__(self, locale):
        super().__init__(convert_charrefs=False)
        self.locale = locale
        self.skip_depth = 0
        self.output = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if self.skip_depth or attributes.get("data-lang-block", self.locale) != self.locale:
            if tag not in VOID_ELEMENTS:
                self.skip_depth += 1
            return
        rendered = []
        for name, value in attrs:
            if name == "data-lang-block":
                continue
            if name == "href" and value:
                target, marker, fragment = value.partition("#")
                if target in ("./", "index.html", "privacy.html", "support.html"):
                    page = "index" if target in ("./", "index.html") else target.removesuffix(".html")
                    value = route(page, self.locale) + marker + fragment
            if name in ("href", "src") and value and value.startswith("assets/") and self.locale == "zh":
                value = "../" + value
            if name == "aria-label" and self.locale == "zh":
                value = SHOT_LABELS.get(value, value)
            if tag == "img" and name == "alt" and value == "TokenWise":
                value = ""  # The adjacent wordmark already names the brand.
            rendered.append(name if value is None else f'{name}="{html.escape(value, quote=True)}"')
        self.output.append("<" + tag + (" " if rendered else "") + " ".join(rendered) + ">")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_ELEMENTS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.skip_depth:
            if tag not in VOID_ELEMENTS:
                self.skip_depth -= 1
        else:
            self.output.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip_depth:
            self.output.append(data)

    def handle_entityref(self, name):
        self.handle_data(f"&{name};")

    def handle_charref(self, name):
        self.handle_data(f"&#{name};")

    def handle_comment(self, data):
        if not self.skip_depth:
            self.output.append(f"<!--{data}-->")

    def handle_decl(self, decl):
        self.output.append(f"<!{decl}>")


class FAQContent(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tag = None
        self.parts = []
        self.question = None
        self.questions = []

    def handle_starttag(self, tag, attrs):
        if tag in ("h3", "p"):
            self.tag = tag
            self.parts = []

    def handle_data(self, data):
        if self.tag:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag != self.tag:
            return
        text = " ".join("".join(self.parts).split())
        if tag == "h3":
            self.question = text
        elif self.question:
            self.questions.append({
                "@type": "Question", "name": self.question,
                "acceptedAnswer": {"@type": "Answer", "text": text},
            })
            self.question = None
        self.tag = None


def structured_data(page, locale, body):
    title, description = PAGES[page][locale]
    url = ORIGIN + route(page, locale)
    language = "zh-CN" if locale == "zh" else "en"
    website = {
        "@type": "WebSite", "@id": ORIGIN + "/#website",
        "name": "TokenWise", "url": ORIGIN + "/", "inLanguage": ["en", "zh-CN"],
    }
    webpage = {
        "@type": "FAQPage" if page == "support" else "WebPage",
        "@id": url + "#webpage", "url": url, "name": title,
        "description": description, "inLanguage": language,
        "isPartOf": {"@id": website["@id"]},
    }
    graph = [website, webpage]
    if page == "index":
        app = {
            "@type": "SoftwareApplication", "@id": ORIGIN + "/#app", "name": "TokenWise",
            "url": ORIGIN + "/", "operatingSystem": "macOS", "applicationCategory": "DeveloperApplication",
            "description": description, "inLanguage": ["en", "zh-CN"], "downloadUrl": APP_STORE,
            "image": ORIGIN + "/assets/icon.png", "screenshot": ORIGIN + f"/assets/{locale}/analysis.webp",
            "featureList": (
                ["AI 编程 Token 用量统计", "项目与模型趋势分析", "对话回看与 Markdown 导出", "额度预警", "本地数据处理"]
                if locale == "zh" else
                ["AI coding token usage tracking", "Usage trends by project and model", "Conversation review and Markdown export", "Token quota alerts", "On-device processing"]
            ),
        }
        graph.append(app)
        webpage["about"] = {"@id": app["@id"]}
    elif page == "support":
        faq = FAQContent()
        faq.feed(body)
        webpage["mainEntity"] = faq.questions
    return {"@context": "https://schema.org", "@graph": graph}


def head(page, locale, body):
    title, description = (html.escape(value, quote=True) for value in PAGES[page][locale])
    canonical = ORIGIN + route(page, locale)
    prefix = "../" if locale == "zh" else ""
    og_locale, alternate = ("zh_CN", "en_US") if locale == "zh" else ("en_US", "zh_CN")
    image_alt = (
        "TokenWise：在 macOS 菜单栏追踪 Claude Code、Codex、OpenCode 和 Gemini 用量"
        if locale == "zh" else "TokenWise: AI coding token usage in the macOS menu bar"
    )
    metadata = [
        '<meta charset="utf-8">', '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{title}</title>", f'<meta name="description" content="{description}">',
        '<meta name="robots" content="index, follow, max-image-preview:large">',
        f'<link rel="canonical" href="{canonical}">',
    ]
    for language, target in (("en", "en"), ("zh-CN", "zh"), ("x-default", "en")):
        metadata.append(f'<link rel="alternate" hreflang="{language}" href="{ORIGIN + route(page, target)}">')
    metadata.extend([
        f'<link rel="icon" href="{prefix}assets/favicon.png" type="image/png">',
        '<meta name="theme-color" content="#0a0b0e">',
        '<meta property="og:type" content="website">', '<meta property="og:site_name" content="TokenWise">',
        f'<meta property="og:title" content="{title}">', f'<meta property="og:description" content="{description}">',
        f'<meta property="og:url" content="{canonical}">',
        f'<meta property="og:locale" content="{og_locale}">', f'<meta property="og:locale:alternate" content="{alternate}">',
        f'<meta property="og:image" content="{ORIGIN}/assets/og.png">',
        '<meta property="og:image:type" content="image/png">',
        '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{image_alt}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{title}">', f'<meta name="twitter:description" content="{description}">',
        f'<meta name="twitter:image" content="{ORIGIN}/assets/og.png">', f'<meta name="twitter:image:alt" content="{image_alt}">',
        f'<link rel="stylesheet" href="{prefix}assets/styles.css">',
        '<script type="application/ld+json">',
        json.dumps(structured_data(page, locale, body), ensure_ascii=False, indent=2), '</script>',
    ])
    return "\n".join(metadata)


def render(page, locale):
    template = (ROOT / "tools/templates" / (page + ".html.in")).read_text(encoding="utf-8")
    template = template.replace("{{ language }}", "zh-CN" if locale == "zh" else "en").replace("{{ locale }}", locale)
    template = template.replace("{{ language_switcher }}", language_switcher(page, locale))
    parser = LocalizeHTML(locale)
    parser.feed(template)
    body = "".join(parser.output)
    output = body.replace("{{ head }}", head(page, locale, body))
    output = "\n".join(line.rstrip() for line in output.splitlines()) + "\n"
    return re.sub(r"\n{3,}", "\n\n", output)


def sitemap():
    namespace = "http://www.sitemaps.org/schemas/sitemap/0.9"
    xhtml = "http://www.w3.org/1999/xhtml"
    ET.register_namespace("", namespace)
    ET.register_namespace("xhtml", xhtml)
    root = ET.Element(f"{{{namespace}}}urlset")
    for page in PAGES:
        for locale in ("en", "zh"):
            entry = ET.SubElement(root, f"{{{namespace}}}url")
            ET.SubElement(entry, f"{{{namespace}}}loc").text = ORIGIN + route(page, locale)
            for language, target in (("en", "en"), ("zh-CN", "zh"), ("x-default", "en")):
                ET.SubElement(entry, f"{{{xhtml}}}link", {"rel": "alternate", "hreflang": language, "href": ORIGIN + route(page, target)})
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def main():
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--check", action="store_true", help="Fail if committed pages need rebuilding")
    args = arguments.parse_args()
    outputs = {"sitemap.xml": sitemap(), "robots.txt": f"User-agent: *\nAllow: /\nDisallow: /tools/\n\nSitemap: {ORIGIN}/sitemap.xml\n"}
    for page in PAGES:
        for locale in ("en", "zh"):
            target = route(page, locale).lstrip("/")
            if not target or target.endswith("/"):
                target += "index.html"
            outputs[target] = render(page, locale)
    stale = []
    for name, content in outputs.items():
        destination = ROOT / name
        if args.check:
            if not destination.exists() or destination.read_text(encoding="utf-8") != content:
                stale.append(name)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content, encoding="utf-8")
    if stale:
        raise SystemExit("Rebuild with python3 tools/build_site.py: " + ", ".join(stale))
    print(f"{'Checked' if args.check else 'Built'} {len(outputs)} static files.")


if __name__ == "__main__":
    main()
