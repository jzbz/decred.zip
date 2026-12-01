#!/usr/bin/env python3
"""Generate index.html for decred.zip from resources.txt and styles.css.

Usage:
  python3 build.py               # regenerate index.html
  python3 build.py --check       # exit non-zero if index.html is out of date
  python3 build.py --check-links # verify all resource URLs respond over HTTP(S)
"""

import argparse
import concurrent.futures
import html
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "resources.txt"
CSS = ROOT / "styles.css"
OUT = ROOT / "index.html"

SITE_NAME = "decred.zip"
TAGLINE = "An archive of Decred resources"
DESCRIPTION = (
    f"{TAGLINE}. A curated index of Decred ecosystem websites, "
    "explorers, tools, and governance."
)
SITE_URL = "https://decred.zip"
OG_IMAGE = SITE_URL + "/og.png"

ALLOWED_SCHEMES = {"http", "https"}


def slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "section"


def normalize_url(url):
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or "").lower()
    port = f":{parsed.port}" if parsed.port else ""
    path = parsed.path.rstrip("/")
    return f"{parsed.scheme.lower()}://{host}{port}{path}?{parsed.query}"


def parse(text):
    """Return a list of (section_title, [ (name, url, desc), ... ])."""
    sections = []
    current = None
    seen_urls = {}
    errors = []

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("## "):
            title = line[3:].strip()
            if not title:
                errors.append(f"line {lineno}: empty section heading")
                continue
            current = (title, [])
            sections.append(current)
            continue
        if line.startswith("#"):
            continue

        pipe_count = line.count("|")
        if pipe_count == 0:
            errors.append(f"line {lineno}: malformed entry (missing '|'): {raw!r}")
            continue
        if pipe_count == 1:
            name, desc = (p.strip() for p in line.split("|", 1))
            url = name
        else:
            name, url, desc = (p.strip() for p in line.split("|", 2))

        if not name or not url or not desc:
            errors.append(f"line {lineno}: empty field in entry: {raw!r}")
            continue

        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
            url = "https://" + url

        parsed = urllib.parse.urlsplit(url)
        try:
            _ = parsed.port
        except ValueError:
            errors.append(f"line {lineno}: invalid port in URL {url!r}")
            continue
        if parsed.scheme.lower() not in ALLOWED_SCHEMES or not parsed.netloc:
            errors.append(f"line {lineno}: invalid URL {url!r}")
            continue

        norm = normalize_url(url)
        if norm in seen_urls:
            errors.append(
                f"line {lineno}: duplicate URL {url!r} (first seen on line {seen_urls[norm]})"
            )
            continue
        seen_urls[norm] = lineno

        if current is None:
            current = ("Resources", [])
            sections.append(current)
        current[1].append((name, url, desc))

    if errors:
        for err in errors:
            sys.stderr.write(f"error: {SRC.name}: {err}\n")
        sys.exit(1)

    return sections


def resolve_updated_date(explicit_date=None):
    """Return a deterministic YYYY-MM-DD date for resources.txt."""
    if explicit_date:
        return explicit_date
    try:
        dirty = subprocess.run(
            ["git", "-C", str(ROOT), "status", "--porcelain", "--", SRC.name],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        if dirty:
            return date.today().isoformat()
        committed = subprocess.run(
            ["git", "-C", str(ROOT), "log", "-1", "--format=%cs", "--", SRC.name],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", committed):
            return committed
    except (OSError, subprocess.CalledProcessError):
        pass
    return date.fromtimestamp(SRC.stat().st_mtime).isoformat()


def esc(s):
    return html.escape(s, quote=True)


ARROW_USE = '<svg class="card__arrow" aria-hidden="true"><use href="#icon-arrow"/></svg>'

SEARCH_ICON = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
    'aria-hidden="true"><circle cx="11" cy="11" r="7"/>'
    '<path d="m21 21-4.3-4.3"/></svg>'
)


def render(sections, css_text, updated):
    total = sum(len(items) for _, items in sections)
    blocks = []
    used_slugs = set()

    for title, items in sections:
        base_slug = slugify(title)
        slug = base_slug
        n = 2
        while slug in used_slugs:
            slug = f"{base_slug}-{n}"
            n += 1
        used_slugs.add(slug)

        cards = []
        for name, url, desc in items:
            cards.append(
                '            <a class="card" href="{url}">\n'
                '              <span class="card__head">'
                '<span class="card__name">{name}</span>{arrow}</span>\n'
                '              <p class="card__desc">{desc}</p>\n'
                "            </a>".format(
                    url=esc(url),
                    name=esc(name),
                    desc=esc(desc),
                    arrow=ARROW_USE,
                )
            )
        blocks.append(
            '        <section class="section" id="{slug}" aria-labelledby="{slug}-title">\n'
            '          <h2 class="section__title" id="{slug}-title">'
            '<a class="section__anchor" href="#{slug}">{title}</a></h2>\n'
            '          <div class="grid">\n{cards}\n          </div>\n'
            "        </section>".format(
                slug=esc(slug),
                title=esc(title),
                cards="\n".join(cards),
            )
        )

    sections_html = "\n".join(blocks)
    safe_css = css_text.strip().replace("</style", "<\\/style")

    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="color-scheme" content="dark" />
    <meta name="theme-color" content="#0a0e1a" />
    <meta name="referrer" content="strict-origin" />
    <title>{SITE_NAME} · {TAGLINE}</title>
    <meta name="description" content="{esc(DESCRIPTION)}" />
    <link rel="canonical" href="{SITE_URL}/" />
    <meta property="og:site_name" content="{SITE_NAME}" />
    <meta property="og:title" content="{SITE_NAME}" />
    <meta property="og:description" content="{esc(DESCRIPTION)}" />
    <meta property="og:type" content="website" />
    <meta property="og:url" content="{SITE_URL}/" />
    <meta property="og:image" content="{OG_IMAGE}" />
    <meta property="og:image:type" content="image/png" />
    <meta property="og:image:width" content="1200" />
    <meta property="og:image:height" content="630" />
    <meta property="og:image:alt" content="{SITE_NAME} — {esc(TAGLINE)}" />
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:title" content="{SITE_NAME}" />
    <meta name="twitter:description" content="{esc(DESCRIPTION)}" />
    <meta name="twitter:image" content="{OG_IMAGE}" />
    <meta name="twitter:image:alt" content="{SITE_NAME} — {esc(TAGLINE)}" />
    <link rel="icon" type="image/svg+xml" href="dcr.svg" />
    <link rel="alternate icon" href="favicon.ico" />
    <link rel="apple-touch-icon" sizes="180x180" href="apple-touch-icon.png" />
    <link rel="preload" href="fonts/inter-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin />
    <style>
{safe_css}
    </style>
    <noscript><style>.toolbar {{ display: none; }}</style></noscript>
  </head>
  <body>
    <svg hidden aria-hidden="true">
      <symbol id="icon-arrow" viewBox="0 0 24 24">
        <path d="M7 17 17 7M8 7h9v9" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
      </symbol>
    </svg>

    <header class="site-header">
      <div class="wrap">
        <h1 class="site-title">
          <a class="brand" href="/">
            <img class="brand__logo" src="dcr.svg" alt="" width="56" height="56" />
            <span class="brand__name">decred<span class="tld">.zip</span></span>
          </a>
        </h1>
        <p class="tagline">{esc(TAGLINE)}</p>
        <div class="toolbar">
          <label class="search">
            {SEARCH_ICON}
            <input id="filter" type="search" placeholder="Filter {total} resources…" autocomplete="off" aria-label="Filter resources" />
            <kbd class="search__kbd" aria-hidden="true">/</kbd>
          </label>
        </div>
        <p class="sr-only" id="filter-status" role="status" aria-live="polite"></p>
      </div>
    </header>

    <main>
      <div class="wrap">
{sections_html}
        <p class="no-results" id="no-results" role="status" hidden>
          No resources match your search.
          <button type="button" class="no-results__reset" id="reset-filter">Clear filter</button>
        </p>
      </div>
    </main>

    <footer class="site-footer">
      <div class="wrap site-footer__inner">
        <a class="brand brand--sm" href="/">
          <img class="brand__logo brand__logo--sm" src="dcr.svg" alt="" width="30" height="30" />
          <span class="brand__name brand__name--sm">decred<span class="tld">.zip</span></span>
        </a>
        <p class="site-footer__tagline">An archive of <span class="count">{total}</span> Decred resources, hand-picked and kept current.</p>
        <p class="site-footer__meta">Last updated {updated}</p>
      </div>
    </footer>

    <script>
      // Lightweight, progressive-enhancement filter. Works without it too.
      (function () {{
        var input = document.getElementById("filter");
        if (!input) return;
        var wrap = input.closest(".search");
        var empty = document.getElementById("no-results");
        var resetBtn = document.getElementById("reset-filter");
        var status = document.getElementById("filter-status");
        var total = 0;

        var sections = Array.prototype.slice.call(document.querySelectorAll(".section")).map(function (el) {{
          var heading = el.querySelector(".section__title");
          var sectionText = heading ? heading.textContent : "";
          var cards = Array.prototype.slice.call(el.querySelectorAll(".card")).map(function (card) {{
            total++;
            var href = card.getAttribute("href") || "";
            return {{
              el: card,
              text: (card.textContent + " " + href + " " + sectionText).toLowerCase()
            }};
          }});
          return {{ el: el, cards: cards }};
        }});

        function syncQuery(raw) {{
          if (!window.history || !window.history.replaceState || !window.URLSearchParams) return;
          try {{
            var url = new URL(window.location.href);
            if (raw) url.searchParams.set("q", raw);
            else url.searchParams.delete("q");
            window.history.replaceState(null, "", url.pathname + url.search + url.hash);
          }} catch (e) {{}}
        }}

        function applyFilter(updateUrl) {{
          var raw = input.value.trim();
          var terms = raw ? raw.toLowerCase().split(/\\s+/) : [];
          if (wrap) wrap.classList.toggle("search--has-value", raw.length > 0);
          var visibleTotal = 0;

          sections.forEach(function (sec) {{
            var visible = 0;
            sec.cards.forEach(function (item) {{
              var match = true;
              for (var i = 0; i < terms.length; i++) {{
                if (item.text.indexOf(terms[i]) === -1) {{
                  match = false;
                  break;
                }}
              }}
              item.el.hidden = !match;
              if (match) visible++;
            }});
            sec.el.hidden = visible === 0;
            visibleTotal += visible;
          }});

          if (empty) empty.hidden = visibleTotal > 0;
          if (status) {{
            status.textContent = raw
              ? "Showing " + visibleTotal + " of " + total + " resources."
              : "";
          }}
          if (updateUrl) syncQuery(raw);
        }}

        if (window.URLSearchParams && !input.value) {{
          var initial = new URLSearchParams(window.location.search).get("q");
          if (initial) input.value = initial;
        }}

        input.addEventListener("input", function () {{ applyFilter(true); }});
        if (resetBtn) {{
          resetBtn.addEventListener("click", function () {{
            input.value = "";
            applyFilter(true);
            input.focus();
          }});
        }}

        document.addEventListener("keydown", function (e) {{
          if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey) {{
            var active = document.activeElement;
            var tag = active ? active.tagName : "";
            if (tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT" && !(active && active.isContentEditable)) {{
              e.preventDefault();
              input.focus();
              input.select();
            }}
          }} else if (e.key === "Escape" && document.activeElement === input) {{
            if (input.value) {{
              input.value = "";
              applyFilter(true);
            }}
            input.blur();
          }}
        }});

        window.addEventListener("pageshow", function () {{ applyFilter(false); }});
        applyFilter(false);
      }})();
    </script>
  </body>
</html>
"""


def check_one_link(item, timeout):
    name, url = item
    headers = {"User-Agent": "decred.zip-link-checker/1.0 (+https://decred.zip)"}
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = resp.getcode()
                if 200 <= code < 400:
                    return (name, url, True, str(code))
                if method == "HEAD":
                    continue
                return (name, url, False, f"HTTP {code}")
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code in (400, 403, 405, 406, 501):
                continue
            return (name, url, False, f"HTTP {exc.code}")
        except Exception as exc:
            if method == "HEAD":
                continue
            return (name, url, False, str(exc))
    return (name, url, False, "unknown error")


def check_links(sections, timeout):
    items = [(name, url) for _, entries in sections for name, url, _ in entries]
    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda item: check_one_link(item, timeout), items))
    for name, url, ok, detail in results:
        marker = "OK" if ok else "FAIL"
        print(f"[{marker:4}] {name} ({url}) — {detail}")
        if not ok:
            failures.append((name, url, detail))
    if failures:
        sys.stderr.write(f"\n{len(failures)} of {len(items)} link(s) failed.\n")
        return 1
    print(f"\nAll {len(items)} links OK.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Build index.html for decred.zip.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify index.html matches freshly generated output without writing.",
    )
    parser.add_argument(
        "--check-links",
        action="store_true",
        help="Check that all URLs in resources.txt respond over HTTP(S).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="Per-request timeout in seconds for --check-links (default: 15).",
    )
    parser.add_argument(
        "--date",
        help="Override the 'Last updated' YYYY-MM-DD string.",
    )
    args = parser.parse_args()

    if not SRC.exists():
        sys.exit(f"error: {SRC} not found")
    if not CSS.exists():
        sys.exit(f"error: {CSS} not found")

    sections = parse(SRC.read_text(encoding="utf-8"))

    if args.check_links:
        sys.exit(check_links(sections, args.timeout))

    total = sum(len(items) for _, items in sections)
    updated = resolve_updated_date(args.date)
    rendered = render(sections, CSS.read_text(encoding="utf-8"), updated)

    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != rendered:
            sys.stderr.write(
                f"error: {OUT.relative_to(ROOT)} is out of date — run `python3 build.py`.\n"
            )
            sys.exit(1)
        print(f"{OUT.relative_to(ROOT)} is up to date ({total} resources in {len(sections)} sections).")
        return

    OUT.write_text(rendered, encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} — {total} resources in {len(sections)} sections.")


if __name__ == "__main__":
    main()
