#!/usr/bin/env python3
"""Build the static, server-free site (for GitHub Pages or any file host) into ``site/``.

Usage: python3 tools/build_static.py [output_dir]

The site is the same web app, with the JavaScript engine (static_src/engine.js)
doing the work in the browser. Nothing is fetched from the internet; a service
worker caches the files so the app also works offline and can be installed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from accessforge import __version__  # noqa: E402
from accessforge.accessibility import (  # noqa: E402
    UI_STRINGS, ReadingSettings, config_json, load_asset, render_controls,
)

SRC = ROOT / "static_src"

ICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="96" fill="#0b57d0"/><text x="256" y="360" font-family="Arial, sans-serif" font-size="320" font-weight="700" text-anchor="middle" fill="#fff">A</text></svg>
"""

MANIFEST = {
    "name": "AccessForge",
    "short_name": "AccessForge",
    "description": "Turn lessons into accessible study pages. Works offline.",
    "start_url": "./",
    "scope": "./",
    "display": "standalone",
    "background_color": "#f6f7fb",
    "theme_color": "#0b57d0",
    "lang": "ar",
    "icons": [{"src": "icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}],
}

SW = """/* AccessForge service worker: cache-first, same-origin only. */
const CACHE = 'accessforge-%(version)s';
const FILES = %(files)s;
self.addEventListener('install', e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET' || new URL(e.request.url).origin !== self.location.origin) return;
  e.respondWith(caches.match(e.request).then(hit => hit || fetch(e.request)));
});
"""


def build(out: Path) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    default = ReadingSettings()
    config = json.loads(config_json(default, "en"))
    config.pop("strings", None)
    assets = {
        "version": __version__,
        "strings": UI_STRINGS,
        "template": load_asset("lesson.html"),
        "css": load_asset("lesson.css"),
        "js": load_asset("lesson.js"),
        "controls": {"en": render_controls("en", default), "ar": render_controls("ar", default)},
        "config": config,
    }
    (out / "assets.js").write_text("window.AF_ASSETS = " + json.dumps(assets, ensure_ascii=False) + ";\n", encoding="utf-8")
    for name in ("engine.js", "docx.js"):
        (out / name).write_text((SRC / name).read_text(encoding="utf-8"), encoding="utf-8")
    (out / "app.css").write_text(load_asset("app.css"), encoding="utf-8")
    (out / "app.js").write_text(load_asset("app.js"), encoding="utf-8")
    (out / "boot.js").write_text("window.AF_STATIC = true;\nAFEngine.setAssets(window.AF_ASSETS);\n"
                                 "if ('serviceWorker' in navigator && location.protocol.startsWith('http')) {\n"
                                 "  navigator.serviceWorker.register('sw.js').catch(function () {});\n}\n", encoding="utf-8")
    (out / "icon.svg").write_text(ICON, encoding="utf-8")
    (out / "manifest.webmanifest").write_text(json.dumps(MANIFEST, indent=2) + "\n", encoding="utf-8")
    html = load_asset("app.html")
    html = html.replace('<link rel="stylesheet" href="/app.css">',
                        '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; script-src \'self\' \'unsafe-inline\'; '
                        'style-src \'self\' \'unsafe-inline\'; img-src \'self\' data: blob:; frame-src \'self\' about: blob:; '
                        'object-src \'none\'; base-uri \'none\'; form-action \'none\'">\n'
                        '<link rel="manifest" href="manifest.webmanifest">\n<link rel="icon" href="icon.svg" type="image/svg+xml">\n'
                        '<link rel="stylesheet" href="app.css">')
    html = html.replace('<script src="/app.js"></script>',
                        '<script src="assets.js"></script>\n<script src="engine.js"></script>\n<script src="docx.js"></script>\n'
                        '<script src="boot.js"></script>\n<script src="app.js"></script>')
    (out / "index.html").write_text(html, encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    files = ["./", "index.html", "app.css", "app.js", "assets.js", "engine.js", "docx.js", "boot.js", "icon.svg", "manifest.webmanifest"]
    (out / "sw.js").write_text(SW % {"version": __version__, "files": json.dumps(files)}, encoding="utf-8")
    return files


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site"
    names = build(target)
    print(f"static site written to {target} ({len(names)} files)")
