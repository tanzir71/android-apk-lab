#!/usr/bin/env python3
"""Checks the data and the built site. Run after tools/build.py.

    python tools/check.py               # everything except the network
    python tools/check.py --external    # also HEAD-check external links (warnings only)

Fails on: schema errors, broken internal links or anchors, italics, text colour pairs
under WCAG AA (4.5:1), pages over budget (HTML 60 KB, CSS 30 KB and JS 25 KB per page,
the internal /_kitchen/ page excepted for CSS),
images without alt, invalid JSON or JSON Feed, wrong canonical URLs, and any page
asset loaded from another host at runtime.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import jsonschema

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, OUT_DIR, ROOT, SCHEMA_DIR, SITE_DIR, load_json, load_yaml  # noqa: E402

# Text colour pairs in use (foreground token, background token). Keep in step with site.css.
TEXT_PAIRS = [
    ("ink", "paper"), ("ink", "surface"), ("ink", "sunken"),
    ("ink-2", "paper"), ("ink-2", "surface"), ("ink-2", "sunken"),
    ("muted", "paper"), ("muted", "surface"), ("muted", "sunken"),
    ("warn", "warn-soft"), ("ok", "ok-soft"), ("risk", "risk-soft"), ("accent", "accent-soft"),
    ("ink", "warn-soft"), ("ink-2", "warn-soft"), ("ink", "ok-soft"), ("ink", "risk-soft"),
    ("on-night", "night"), ("on-night-muted", "night"), ("on-night", "night-2"), ("on-night-muted", "night-2"),
    ("on-night", "accent"),
]
SKIP_SCHEMES = ("mailto:", "tel:", "obtainium:", "intent:", "data:", "javascript:")


class Problems:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


# --------------------------------------------------------------------------- data


def check_data(p: Problems) -> None:
    import build  # validates every app.yaml and release file against its schema

    try:
        data = build.load_all()
    except build.BuildError as exc:
        p.error(f"schema: {exc}")
        return
    labels = data["labels"]
    for slug, rel in data["releases"].items():
        for ver in rel["versions"]:
            for perm in ver["permissions"]:
                if perm not in labels:
                    p.error(f"data/releases/{slug}.json: {perm} has no label in data/permissions.yaml")
    ids = [r["id"] for r in data["rules"]]
    if len(ids) != len(set(ids)):
        p.error("data/rules.yaml: duplicate rule ids")
    for r in data["rules"]:
        for key in ("id", "title", "kind", "applies_when", "sources", "last_checked"):
            if key not in r:
                p.error(f"data/rules.yaml: rule {r.get('id', '?')} is missing {key}")


# --------------------------------------------------------------------------- html


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.links: list[tuple[str, str]] = []      # (tag.attr, url)
        self.assets: list[tuple[str, str]] = []     # runtime-loaded urls
        self.imgs_missing_alt = 0
        self.imgs_empty_alt = 0
        self.canonical: str | None = None
        self.scripts: list[str] = []
        self.styles: list[str] = []
        self.inline_italic = False
        self._hidden_depth: list[bool] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if a.get("name") and tag == "a":
            self.ids.add(a["name"])
        style = a.get("style") or ""
        if re.search(r"font-style\s*:\s*(italic|oblique)", style):
            self.inline_italic = True
        hidden = a.get("aria-hidden") == "true" or (self._hidden_depth and self._hidden_depth[-1])
        if tag not in VOID:
            self._hidden_depth.append(bool(hidden))
        if tag == "a" and a.get("href"):
            self.links.append(("a.href", a["href"]))
        if tag == "link":
            rel = (a.get("rel") or "").lower()
            if rel == "canonical":
                self.canonical = a.get("href")
            elif a.get("href") and rel in ("stylesheet", "preload", "icon"):
                self.assets.append(("link.href", a["href"]))
                self.links.append(("link.href", a["href"]))
                if rel == "stylesheet":
                    self.styles.append(a["href"])
            elif a.get("href"):
                self.links.append(("link.href", a["href"]))
        if tag == "script" and a.get("src"):
            self.assets.append(("script.src", a["src"]))
            self.links.append(("script.src", a["src"]))
            self.scripts.append(a["src"])
        if tag == "img":
            if a.get("src"):
                self.assets.append(("img.src", a["src"]))
                self.links.append(("img.src", a["src"]))
            for part in (a.get("srcset") or "").split(","):
                if part.strip():
                    url = part.strip().split()[0]
                    self.assets.append(("img.srcset", url))
                    self.links.append(("img.srcset", url))
            if "alt" not in a:
                self.imgs_missing_alt += 1
            elif not a["alt"].strip() and not hidden:
                self.imgs_empty_alt += 1
        if tag in ("source", "iframe", "video", "audio") and a.get("src"):
            self.assets.append((f"{tag}.src", a["src"]))

    def handle_endtag(self, tag):
        if tag not in VOID and self._hidden_depth:
            self._hidden_depth.pop()


VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


def page_url_path(site_dir: Path, f: Path) -> str:
    rel = f.relative_to(site_dir).as_posix()
    return "/" + rel


def resolve(site_dir: Path, base_path: str, page: Path, url: str) -> tuple[Path | None, str]:
    """Map a link on a built page to a file in site_dir, plus its fragment."""
    page_path = page_url_path(site_dir, page)
    u = urlparse(urljoin("http://site" + page_path, url))
    path = unquote(u.path)
    if page.name == "404.html" or url.startswith(base_path):
        if path.startswith(base_path):
            path = "/" + path[len(base_path):]
    target = site_dir / path.lstrip("/")
    if path.endswith("/") or target.is_dir():
        target = target / "index.html"
    return target, u.fragment


def check_site(p: Problems, site_dir: Path, external: bool) -> None:
    site = load_yaml(ROOT / "site.yaml")
    base_url = site["base_url"]
    base_path = urlparse(base_url).path
    budgets = site["budgets"]
    pages = sorted(site_dir.rglob("*.html"))
    if not pages:
        p.error(f"{site_dir} has no HTML; run tools/build.py first")
        return
    parsed: dict[Path, PageParser] = {}
    for f in pages:
        pp = PageParser()
        pp.feed(f.read_text(encoding="utf-8"))
        parsed[f] = pp

    externals: set[str] = set()
    for f, pp in parsed.items():
        rel = f.relative_to(site_dir).as_posix()
        size_kb = f.stat().st_size / 1024
        if size_kb > budgets["html_kb"]:
            p.error(f"{rel}: HTML is {size_kb:.1f} KB, over the {budgets['html_kb']} KB budget")
        js_bytes = 0
        for src in pp.scripts:
            target, _ = resolve(site_dir, base_path, f, src)
            if target and target.exists():
                js_bytes += target.stat().st_size
        if js_bytes / 1024 > budgets["js_kb"]:
            p.error(f"{rel}: {js_bytes / 1024:.1f} KB of JS, over the {budgets['js_kb']} KB budget")
        css_bytes = 0
        for href in pp.styles:
            target, _ = resolve(site_dir, base_path, f, href)
            if target and target.exists():
                css_bytes += target.stat().st_size
        if css_bytes / 1024 > budgets["css_kb"] and "_kitchen" not in rel:
            p.error(f"{rel}: {css_bytes / 1024:.1f} KB of CSS, over the {budgets['css_kb']} KB budget")
        if pp.imgs_missing_alt:
            p.error(f"{rel}: {pp.imgs_missing_alt} image(s) without an alt attribute")
        if pp.imgs_empty_alt:
            p.error(f"{rel}: {pp.imgs_empty_alt} visible image(s) with empty alt text")
        if pp.inline_italic:
            p.error(f"{rel}: inline italic style")
        if f.name != "404.html" and "_kitchen" not in rel:
            want = base_url + (rel[: -len("index.html")] if rel.endswith("index.html") else rel)
            if pp.canonical != want:
                p.error(f"{rel}: canonical is {pp.canonical!r}, expected {want!r}")
        for kind, url in pp.assets:
            if urlparse(url).scheme in ("http", "https") or url.startswith("//"):
                p.error(f"{rel}: {kind} loads {url} from another host at runtime")
        for kind, url in pp.links:
            if url.startswith(SKIP_SCHEMES):
                continue
            pu = urlparse(url)
            if pu.scheme in ("http", "https"):
                externals.add(url)
                continue
            if url.startswith("#"):
                frag = url[1:]
                if frag and frag not in pp.ids:
                    p.error(f"{rel}: {kind} {url} has no matching id on the page")
                continue
            target, frag = resolve(site_dir, base_path, f, url)
            if not target.exists():
                p.error(f"{rel}: {kind} {url} is broken ({target.relative_to(site_dir).as_posix()} missing)")
                continue
            if frag and target.suffix == ".html":
                tp = parsed.get(target)
                if tp and frag not in tp.ids:
                    p.error(f"{rel}: {kind} {url} points at a missing anchor")

    # Every app URL from the old site must still resolve (decision D6).
    for app_dir in sorted((ROOT / "apps").iterdir()):
        if (app_dir / "app.yaml").exists() and not (site_dir / app_dir.name / "index.html").exists():
            p.error(f"/{app_dir.name}/ does not resolve")

    for name in ("apps.json", "feed.json"):
        f = site_dir / name
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            p.error(f"{name}: {exc}")
            continue
        if name == "feed.json":
            try:
                jsonschema.validate(doc, load_json(SCHEMA_DIR / "jsonfeed-1.1.schema.json"))
            except jsonschema.ValidationError as exc:
                p.error(f"feed.json is not valid JSON Feed 1.1: {exc.message} at {'/'.join(map(str, exc.absolute_path))}")
    for name in ("llms.txt", "sitemap.xml", "robots.txt", "404.html"):
        if not (site_dir / name).exists():
            p.error(f"{name} is missing")

    if external:
        for url in sorted(externals):
            problem = external_status(url)
            if problem:
                p.warn(f"external {url}: {problem}")


def external_status(url: str) -> str | None:
    """None when the link works. HEAD first; some hosts (support.google.com) answer
    HEAD with 404 but serve the page, so any HEAD error is retried as a GET."""
    headers = {"User-Agent": "Mozilla/5.0 (compatible; apk-lab-check)"}
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status < 400:
                    return None
                problem = f"HTTP {resp.status}"
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429):   # bot walls and rate limits say nothing about the link
                return None
            problem = f"HTTP {exc.code}"
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            problem = str(exc)
    return problem


# --------------------------------------------------------------------------- css


def css_tokens(text: str) -> dict[str, str]:
    return {m.group(1): m.group(2).upper() for m in re.finditer(r"--([a-z0-9-]+)\s*:\s*(#[0-9A-Fa-f]{6})", text)}


def luminance(hex_colour: str) -> float:
    def ch(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def check_css(p: Problems) -> dict[tuple[str, str], float]:
    tokens_css = (SITE_DIR / "static/css/tokens.css").read_text(encoding="utf-8")
    site_css = "".join(f.read_text(encoding="utf-8") for f in sorted((SITE_DIR / "static/css").glob("*.css")) if f.name != "tokens.css")
    both = tokens_css + site_css
    if re.search(r"font-style\s*:\s*(italic|oblique)", both):
        p.error("CSS sets an italic or oblique font-style")
    reset = re.search(r"([^{}]+)\{\s*font-style\s*:\s*normal", re.sub(r"/\*.*?\*/", "", tokens_css, flags=re.S))
    needed = {"em", "i", "cite", "address", "dfn"}
    have = {s.strip() for s in reset.group(1).split(",")} if reset else set()
    if not needed <= have:
        p.error(f"tokens.css must reset font-style on {', '.join(sorted(needed - have))}")
    tokens = css_tokens(tokens_css)
    tokens.setdefault("white", "#FFFFFF")
    out = {}
    for fg, bg in TEXT_PAIRS:
        if fg not in tokens or bg not in tokens:
            p.error(f"contrast: token --{fg if fg not in tokens else bg} is not defined")
            continue
        ratio = contrast(tokens[fg], tokens[bg])
        out[(fg, bg)] = ratio
        if ratio < 4.5:
            p.error(f"contrast: --{fg} on --{bg} is {ratio:.2f}:1, under 4.5:1")
    # Hard-coded colours outside tokens.css should stay rare; list them as warnings.
    for m in re.finditer(r"(?<![-\w])color\s*:\s*(#[0-9A-Fa-f]{3,6})", site_css):
        if m.group(1).upper() not in ("#FFF", "#FFFFFF"):
            p.warn(f"CSS: hard-coded text colour {m.group(1)}")
    return out


# --------------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", default=str(OUT_DIR), help="built site folder (default _site)")
    ap.add_argument("--external", action="store_true", help="HEAD-check external links; failures are warnings")
    ap.add_argument("--verbose", action="store_true", help="print every contrast ratio")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    p = Problems()
    check_data(p)
    ratios = check_css(p)
    check_site(p, Path(args.site), args.external)
    if args.verbose:
        for (fg, bg), r in sorted(ratios.items(), key=lambda kv: kv[1]):
            print(f"  {r:5.2f}  --{fg} on --{bg}")
    for w in p.warnings:
        print(f"warning: {w}")
    for e in p.errors:
        print(f"error: {e}")
    if p.errors:
        print(f"check failed: {len(p.errors)} error(s), {len(p.warnings)} warning(s)")
        return 1
    print(f"check passed ({len(p.warnings)} warning(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
