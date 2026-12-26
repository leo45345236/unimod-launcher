"""Reads the guide for the Help tab and for the web page."""
import re
import paths


def parse(text):
    """[(heading, [(kind, text)])] with kind p, li, ol or img (text is then (file, description))."""
    sections = []
    for line in filter(None, map(str.strip, text.splitlines())):
        image = re.fullmatch(r"!\[(.*?)\]\((.*?)\)", line)
        number = re.match(r"(\d+)\. (.*)", line)
        if line.startswith("## ") or line.startswith("# "):
            sections.append((line.lstrip("# "), []))
        elif image:
            sections[-1][1].append(("img", (image[2], image[1])))
        elif number:
            sections[-1][1].append(("ol", number[2]))
        elif line.startswith("- "):
            sections[-1][1].append(("li", line[2:]))
        else:
            sections[-1][1].append(("p", line))
    return sections


def guide():
    return parse((paths.PROGRAM / "guide/guide.md").read_text("utf-8"))
