"""Make a file:// reader for the two completed reports. No server or keys required."""

import base64
import json

from .providers import ROOT
from .report import markdown
from .samples import CASES


def reader():
    static = ROOT / "scout/static"
    data = {}
    for name in CASES:
        brief = json.loads((ROOT / "samples" / name / "brief.json").read_text())
        data[name] = {"brief": brief, "markdown": markdown(brief)}
    payload = json.dumps(data, ensure_ascii=True).replace("<", r"\u003c")
    page = (static / "index.html").read_text()
    style = (static / "style.css").read_text()
    font = base64.b64encode((static / "dm-sans.woff2").read_bytes()).decode("ascii")
    style = style.replace("/dm-sans.woff2", "data:font/woff2;base64," + font)
    script = (static / "app.js").read_text()
    page = page.replace('<link rel="stylesheet" href="/style.css" />', f"<style>{style}</style>")
    page = page.replace('<script src="/app.js" defer></script>', "").replace('href="/"', 'href="#"')
    return page.replace(
        "</body>", f"<script>window.savedBriefs={payload};</script><script>{script}</script></body>"
    )


if __name__ == "__main__":
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "runs/reader.html").write_text(reader())
