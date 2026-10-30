# TokenWise — Website

Marketing landing page, Privacy Policy, and Support pages for **TokenWise**, a local
token-usage tracker for AI coding tools (Claude Code / Codex / OpenCode / Gemini)
that lives in the macOS menu bar.

- **Live:** https://tokenwise.hiimobapps.cn/
- **简体中文:** https://tokenwise.hiimobapps.cn/zh/
- Privacy Policy — [`privacy.html`](privacy.html)
- Support / FAQ — [`support.html`](support.html)

## Structure

- `tools/templates/*.html.in` — bilingual source templates; edit these, then rebuild
- `tools/build_site.py` — standard-library-only static page and sitemap generator
- `index.html`, `privacy.html`, `support.html` — generated English pages
- `zh/` — generated Simplified Chinese pages, with localized links and metadata
- `robots.txt`, `sitemap.xml` — crawler rules and six canonical public URLs
- `share/index.html` — interactive usage card; intentionally `noindex, follow`
- `assets/styles.css`, `assets/app.js` — shared design system, locale navigation and share-card language toggle
- `assets/{en,zh}/*.webp` — product screenshots per language
- `assets/og.png`, `assets/icon.png`, `assets/favicon.png` — share card & icons

Static HTML/CSS/JS with distinct **EN / 中文** URLs. Each public page ships one
language, a localized title and description, canonical and reciprocal `hreflang`
links, social metadata and JSON-LD. Language links work without JavaScript and
keep users on the equivalent page. Explicit URLs always determine the language;
the share card retains its remembered, in-place language switch. No framework,
tracking or runtime dependencies. Page content remains visible without JavaScript.

## Editing and checking pages

Edit the bilingual templates rather than generated HTML. Keep app pricing claims
out of the templates and structured data unless the current pricing is confirmed.
Then regenerate the committed static files and check them:

```sh
python3 tools/build_site.py
python3 tools/build_site.py --check
python3 tools/check_site.py
node --check assets/app.js
```

The checks cover locale navigation, local resources, unique metadata, JSON-LD,
reciprocal language links, sitemap coverage and the share page's indexing rules.
Preview locally with `python3 -m http.server 8000`.

## Rebuilding image assets

Screenshots under `assets/` are generated from the app's raw screenshots:

```
python tools/build_assets.py --src /path/to/appstore/screenshots/raw
```

## Deploy

Hosted on GitHub Pages from `main`. Pushing to `main` redeploys automatically.

> **Mac App Store:** https://apps.apple.com/cn/app/tokenwise-ai-usage/id6791952329?mt=12

Contact: 494763134@qq.com
