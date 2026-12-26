"""Asks GitHub whether there is a newer version. Sends nothing about the user and downloads nothing."""
import json, re, urllib.request


def number(text):
    found = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(text).strip())
    return tuple(map(int, found.groups())) if found else None


def newer(repo, version):
    """(version, page) of a newer release, or None. Takes a moment: call it on a worker thread."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or ""):
        return None
    try:
        ask = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                     headers={"User-Agent": "UnimodLauncher", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(ask, timeout=10) as answer:
            tag = json.loads(answer.read(1_000_000)).get("tag_name")
    except (OSError, ValueError, AttributeError):
        return None
    if not number(tag) or number(tag) <= number(version):
        return None
    # the address is made here, so an odd answer can't send anyone to another site
    return ".".join(map(str, number(tag))), f"https://github.com/{repo}/releases/latest"
