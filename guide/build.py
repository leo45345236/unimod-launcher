"""Makes guide/index.html from guide.md. Run it after changing the guide."""
import html, sys
from itertools import groupby
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import help_text

STYLE = """body{margin:0;background:#12121b;color:#e4e6ea;font:17px/1.6 "Segoe UI",system-ui,sans-serif}
body::before{content:"";display:block;height:4px;background:linear-gradient(90deg,#1a6dff,#c822ff)}
main{max-width:820px;margin:0 auto;padding:32px 20px 80px}h1{font-size:2.2em;line-height:1.2}h2{margin-top:2.2em}
nav{background:#1b1b29;border-radius:14px;padding:14px 22px}nav a{display:block;padding:3px 0}a{color:#9d8bff}
img{max-width:100%;border-radius:12px;border:1px solid #2a2a3f}li{margin:.35em 0}"""


def page():
    (title, intro), *sections = help_text.guide()
    slug = lambda s: "".join(c if c.isalnum() else "-" for c in s.lower())
    out = [f"<h1>{html.escape(title)}</h1>", *(f"<p>{html.escape(t)}</p>" for _, t in intro),
           "<nav>" + "".join(f'<a href="#{slug(h)}">{html.escape(h)}</a>' for h, _ in sections) + "</nav>"]
    for heading, blocks in sections:
        out.append(f'<h2 id="{slug(heading)}">{html.escape(heading)}</h2>')
        for kind, group in groupby(blocks, key=lambda b: b[0]):
            texts = [t for _, t in group]
            if kind == "img":
                out += [f'<img src="images/{html.escape(f)}" alt="{html.escape(alt)}">' for f, alt in texts]
            elif kind == "p":
                out += [f"<p>{html.escape(t)}</p>" for t in texts]
            else:
                tag = "ol" if kind == "ol" else "ul"
                out.append(f"<{tag}>" + "".join(f"<li>{html.escape(t)}</li>" for t in texts) + f"</{tag}>")
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{html.escape(title)}</title><style>{STYLE}</style></head>\n<body><main>\n" + "\n".join(out) + "\n</main></body></html>\n")


if __name__ == "__main__":
    (HERE / "index.html").write_text(page(), "utf-8")
    print("Wrote", HERE / "index.html")
