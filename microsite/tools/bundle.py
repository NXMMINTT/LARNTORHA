"""Build one self-contained HTML file from microsite/site.
Usage: python bundle.py <site-dir> <input-html> <output-html>
"""
import base64
import json
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
source = root / sys.argv[2]
out = Path(sys.argv[3])
html = source.read_text(encoding="utf-8")
css = (root / "styles.css").read_text(encoding="utf-8")
font_css = (root / "fonts" / "fonts.css").read_text(encoding="utf-8")
mime = {".png": "image/png", ".webp": "image/webp", ".woff2": "font/woff2"}

def uri(path: Path) -> str:
    return f"data:{mime[path.suffix.lower()]};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"

def font_url(match: re.Match[str]) -> str:
    return f"url({uri(root / 'fonts' / match.group(1).strip(chr(34) + chr(39)))})"

font_css = re.sub(r"url\(([^)]+\.woff2)\)", font_url, font_css)
html = html.replace('  <link rel="stylesheet" href="fonts/fonts.css" />\n  <link rel="stylesheet" href="styles.css" />', f"  <style>{font_css}\n{css}</style>")
html = html.replace('    <link rel="stylesheet" href="fonts/fonts.css" />\n    <link rel="stylesheet" href="styles.css" />', f"    <style>{font_css}\n{css}</style>")
html = re.sub(r'\s*<link rel="preload"[^>]+>\n?', "\n", html)
for rel in set(re.findall(r'(?:src|href|srcset)="([^" ]+\.(?:png|webp))"', html)):
    html = html.replace(rel, uri(root / rel))

script_name = re.search(r'<script src="([^"]+)" defer></script>', html).group(1)
script = (root / script_name).read_text(encoding="utf-8")
prefix = ""
if script_name == "app.js":
    assets = {p.relative_to(root).as_posix(): uri(p) for p in sorted((root / "img" / "slides").glob("*.webp"))}
    script = script.replace('image.src = `img/slides/${n}.webp`;', 'image.src = window.__larntorhaAssets[`img/slides/${n}.webp`];')
    script = script.replace('source.srcset = `img/slides/${n}-sm.webp`;', 'source.srcset = window.__larntorhaAssets[`img/slides/${n}-sm.webp`];')
    prefix = f"window.__larntorhaAssets={json.dumps(assets, separators=(',', ':'))};\n"
html = re.sub(r'<script src="[^"]+" defer></script>', f"<script>{prefix}window.addEventListener('DOMContentLoaded',()=>{{\n{script}\n}});</script>", html)
if re.search(r'(?:src|href|srcset)="(?:img|fonts)/', html):
    raise RuntimeError("local asset reference remains")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(html, encoding="utf-8", newline="\n")
print(out.name, out.stat().st_size)
