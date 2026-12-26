"""Sorting the mods for the Library tab."""
import core

STATES = {"All": None, "On": ("Installed", "Partly missing"), "Off": ("Disabled", "Not installed"), "Not finished": ("Not finished yet",)}


def game_of(mod):
    """The game a mod is installed in."""
    return mod.get("target") or (mod["games"] or ["Other"])[0]


def by_game(mods, games):
    """Every game with its mods, games that have mods first: [{name, appid, path, exe, installed, mods}]."""
    found = {g["name"]: {"exe": None, **g, "installed": True, "mods": []} for g in games}
    for m in mods:
        name = game_of(m)
        found.setdefault(name, {"name": name, "appid": m.get("appid"), "path": None, "exe": None, "installed": False, "mods": []})
        found[name]["mods"].append(m)
    return sorted(found.values(), key=lambda g: (not g["mods"], g["name"].lower()))


def search(mods, text, state="All"):
    words, wanted = text.lower().split(), STATES[state]
    return [m for m in mods if all(w in " ".join([m["title"], m["summary"], *m["games"]]).lower() for w in words)
            and (not wanted or core.status(m)[0] in wanted)]
