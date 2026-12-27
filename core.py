"""Everything the launcher does that isn't drawing: find games and mods, play, hand work to Claude or Grok."""
import datetime, hashlib, json, os, re, shutil, subprocess, sys, winreg
from pathlib import Path
import paths

HOME = Path.home()
PROJECTS = HOME / "mods"            # mods requested from the app go here
STEAM = Path("C:/Program Files (x86)/Steam")     # if the registry does not know better
AIS = {"claude": "Claude", "grok": "Grok Build"}
NOT_GAMES = {"228980", "250820", "365670", "431960", "1068820"}  # redistributables, SteamVR, Blender, ...


def expand(p):
    return Path(os.path.expanduser(str(p)))


def chat_dir(folder):
    """Where the conversation and backups of the Change and Fix buttons are."""
    path = os.path.normcase(expand(folder).resolve())
    slug = re.sub(r"[^a-z0-9]+", "-", os.path.basename(path)).strip("-")[:30] or "mod"
    return paths.DATA / "chats" / f"{slug}-{hashlib.sha1(path.encode()).hexdigest()[:8]}"


def off_dir(folder):
    """Where the files of a mod are while it is turned off."""
    return paths.DATA / "disabled" / chat_dir(folder).name


def is_off(folder):
    return (off_dir(folder) / "state.json").is_file()


def removed():
    """The folders of the mods that the user took off the list."""
    found = paths.settings().get("removed")
    return found if isinstance(found, list) else []


def new_folder(root, name):
    """A folder that no mod ever had. One with the name of a deleted mod would stay hidden, and get that mod's old chat."""
    folder, n = root / name, 2
    while folder.exists() or off_dir(folder).exists() or chat_dir(folder).exists() or os.path.normcase(os.path.abspath(folder)) in removed():
        folder, n = root / f"{name}-{n}", n + 1
    return folder


def steam_dir():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            return Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return STEAM


def added_games():
    games = paths.settings().get("games")
    return [g for g in games if isinstance(g, dict) and g.get("name") and g.get("exe")] if isinstance(games, list) else []


def add_game(exe):
    """Remember a game that is not in Steam, by its exe."""
    exe = Path(exe)
    if not exe.is_file():
        raise FileNotFoundError(f"Not found: {exe}")
    game = {"name": exe.stem, "appid": None, "path": str(exe.parent), "exe": str(exe)}
    paths.save_settings(games=[g for g in added_games() if g["exe"] != game["exe"]] + [game])
    return game


def signed_in_accounts(steam):
    """The numbers of the Steam accounts that were used on this PC."""
    try:
        return set(re.findall(r'"(7656119\d{10})"', (steam / "config/loginusers.vdf").read_text("utf-8", "replace")))
    except OSError:
        return set()


def find_games(steam=None):
    """Installed Steam games, Minecraft and added games: [{name, appid, path}, some with exe] sorted by name."""
    steam = steam or steam_dir()
    libs = [steam]
    accounts = signed_in_accounts(steam)
    vdf = steam / "steamapps/libraryfolders.vdf"
    if os.path.isfile(vdf):
        found = re.findall(r'"path"\s+"([^"]+)"', vdf.read_text("utf-8", "replace"))
        libs = [Path(p.replace("\\\\", "\\")) for p in found] or libs
    games = {}
    for lib in libs:
        for acf in (lib / "steamapps").glob("appmanifest_*.acf"):
            t = acf.read_text("utf-8", "replace")
            f = {k: (re.search(rf'"{k}"\s+"([^"]*)"', t) or [0, ""])[1] for k in ("appid", "name", "installdir", "LastOwner")}
            path = lib / "steamapps/common" / f["installdir"]
            if f["appid"] and f["appid"] not in NOT_GAMES and os.path.isdir(path):
                games[f["appid"]] = {"name": f["name"], "appid": int(f["appid"]), "path": str(path), "owned": f["LastOwner"] in accounts}
    norisk = HOME / "AppData/Roaming/norisk/NoRiskClientV3/data/profiles"
    if os.path.isdir(norisk):
        games["mc"] = {"name": "Minecraft", "appid": None, "path": str(norisk)}
    for g in added_games():
        if os.path.isfile(g["exe"]):
            games[g["exe"]] = g
    return sorted(games.values(), key=lambda g: g["name"].lower())


def artwork(appid, steam=None):
    base = (steam or steam_dir()) / "appcache/librarycache" / str(appid)
    for name in ("header.jpg", "library_header.jpg"):
        for p in (base.rglob(name) if appid and os.path.isdir(base) else ()):
            return p
    return None


def screenshots(mod):
    """The folder with the Steam screenshots of the mod's game, or None."""
    appid = mod.get("appid") or next((g.get("appid") for g in find_games() if g["name"] in mod.get("games", [])), None)
    found = [p for p in (steam_dir() / "userdata").glob(f"*/760/remote/{appid}/screenshots") if os.path.isdir(p)] if appid else []
    return str(found[0]) if found else None


def _json(path):
    try:
        return json.loads(Path(path).read_text("utf-8-sig"))
    except (OSError, ValueError):
        return None


def projects(root, name):
    """The folders in root that have a file with this name. Folders that Windows doesn't let us look into are left out."""
    try:
        with os.scandir(root) as found:
            folders = sorted(Path(d.path) for d in found)
    except OSError:
        return []
    return [d for d in folders if os.path.isfile(d / name)]


def load_mods():
    """The known mods, those requested from the app, and any other project with a MODLOG.md."""
    mods = _json(paths.DATA / "mods.json")
    mods = [m for m in mods if isinstance(m, dict) and m.get("folder")] if isinstance(mods, list) else []
    known = {expand(m["folder"]).resolve() for m in mods}
    for d in projects(PROJECTS, "modapp.json"):
        m = _json(d / "modapp.json")
        if isinstance(m, dict):
            mods.append({**m, "folder": str(d), "from_app": True})
            known.add(d.resolve())
    for root in ((HOME, HOME / "Desktop") if paths.settings().get("scan_home") else ()) + (PROJECTS,):
        for log in (d / "MODLOG.md" for d in projects(root, "MODLOG.md")):
            if log.parent.resolve() not in known:
                known.add(log.parent.resolve())
                mods.append(from_modlog(log))
    gone = removed()
    mods = [m for m in mods if os.path.normcase(os.path.abspath(expand(m["folder"]))) not in gone]
    for i, m in enumerate(mods):         # facts Claude updated through Change or Fix
        newer = None if m.get("from_app") else _json(chat_dir(m["folder"]) / "mod.json")
        if isinstance(newer, dict):
            mods[i] = {**m, **newer, "folder": m["folder"]}
    for m in mods:
        for key, default in (("title", "Untitled mod"), ("summary", ""), ("how", ""), ("date", "")):
            m[key] = str(m.get(key) or default)
        for key in ("games", "changes", "files", "play"):
            m[key] = m[key] if isinstance(m.get(key), list) else []
        # an AI writes these facts, so they can have any form. One odd mod must not break the whole list
        m["games"], m["files"] = ([str(x) for x in m[key] if isinstance(x, str) and x.strip()] for key in ("games", "files"))
        m["play"] = [a for a in m["play"] if isinstance(a, dict) and (a.get("steam") or a.get("exe"))]
        if not isinstance(m.get("notes"), str):
            m["notes"] = "MODLOG.md"
        if not isinstance(m.get("target"), str):
            m["target"] = None
        for key in ("originals", "community"):
            if key in m and not isinstance(m[key], dict):
                del m[key]
    return sorted(mods, key=lambda m: m["date"], reverse=True)


def from_modlog(log):
    try:
        first = next((l for l in log.read_text("utf-8", "replace").splitlines() if l.startswith("#")), log.parent.name)
    except OSError:                      # another program has it open
        first = log.parent.name
    day = datetime.date.fromtimestamp(log.stat().st_mtime).isoformat()
    return {"title": re.sub(r"^#+\s*(MODLOG\W*)?", "", first) or log.parent.name, "date": day,
            "summary": "Found by its MODLOG. Open the notes for details.", "folder": str(log.parent), "notes": "MODLOG.md"}


def status(mod):
    """(label, colour) from what is really on disk."""
    if mod.get("folder") and is_off(mod["folder"]):
        return "Disabled", "#8a8f98"
    if mod.get("state") == "working":
        return "Not finished yet", "#d9a441"
    files = mod["files"]
    there = sum(os.path.exists(expand(f)) for f in files)
    if not files:
        return "Unknown", "#8a8f98"
    if there == len(files):
        return "Installed", "#4caf6d"
    return ("Partly missing", "#d9a441") if there else ("Not installed", "#d9605a")


def play(action):
    if action.get("steam"):
        os.startfile(f"steam://rungameid/{int(action['steam'])}")
        return
    exe = expand(action["exe"])
    if not exe.is_file():
        raise FileNotFoundError(f"Not found: {exe}")
    if exe.suffix.lower() in (".bat", ".cmd"):
        os.startfile(exe, cwd=str(exe.parent))
    else:
        subprocess.Popen([str(exe), *map(str, action.get("args", []))], cwd=exe.parent, env=clean_env())


REQUEST = """# Mod request

Written by the user in their Unimod Launcher app.

## Games
{games}

Change this game: {target}. Any other game listed is only there for ideas or content.
Mods from this app are for the user's own play on this PC. If one uses content of another listed game, it reads it from the
user's own installed copy, which is never changed. What comes out stays on this PC and is never uploaded.

## What the user wants
{text}

## How to work
- Use the `universal-modder:mod-any-game` skill.
- This folder is the project folder. Keep a `MODLOG.md` here.
- Back up saves before touching them, and prefer adding files over changing the game's own files.
- Offline or private play only. If a game has anti-cheat that forbids mods, say so and stop.
- Keep `modapp.json` in this folder up to date, because the app shows it. When the mod is installed and
  tested, set `state` to "done" and fill in:
  - `title`, `summary`: short, plain language
  - `changes`: list of plain sentences saying what was changed
  - `files`: full paths of every file added to or changed in the game. Also list the mod loader and libraries this mod
    needs, even if they were already there for another mod: the app keeps shared files as long as a mod needs them.
    Leave out logs and caches, and never list a folder that also holds other mods or the game's own files
  - `originals`: for each of the game's own files you changed, its full path and the full path of your backup of the
    original, as {{"<game file>": "<backup>"}}. Use {{}} if you only added files. The app needs it to turn the mod off.
  - `taken`: the names of the games whose models, pictures, sounds, maps or other files are in this mod. Use [] if everything
    is newly made. The app never shares a mod with such content
  - `how`: how to reach the mod in the game, with keys
  - `play`: list of buttons, each {{"label": "Play", "steam": <appid>}} or {{"label": "Play", "exe": "<path>", "args": []}}
"""


def new_project(games, text, root=None, target=0):
    """Create the project folder with the request in it. `target` is the game that gets modded. Returns the folder."""
    main = games[target]
    root = root or PROJECTS
    slug = re.sub(r"[^a-z0-9]+", "-", " ".join([main["name"], text]).lower()).strip("-")[:48].strip("-") or "mod"
    folder = new_folder(root, slug)
    folder.mkdir(parents=True)
    listing = "\n".join(f"- {g['name']} (Steam {g['appid'] or 'no'}): `{g['path']}`" for g in games)
    (folder / "REQUEST.md").write_text(REQUEST.format(games=listing, text=text, target=main["name"]), "utf-8")
    appid = main["appid"]
    play = {"steam": appid} if appid else {"exe": main["exe"]} if main.get("exe") else None
    (folder / "modapp.json").write_text(json.dumps({
        "title": text.splitlines()[0][:60], "summary": text, "games": [g["name"] for g in games], "target": main["name"], "appid": appid,
        "date": datetime.date.today().isoformat(), "state": "working", "changes": [], "files": [], "taken": [], "how": "",
        "play": [{"label": "Play", **play}] if play else [], "notes": "MODLOG.md"},
        indent=1, ensure_ascii=False), "utf-8")
    return folder


def ai_exe(ai):
    name, usual = {"claude": ("claude", ".local/bin/claude.exe"), "grok": ("grok", ".grok/bin/grok.exe")}[ai]
    found = shutil.which(name)
    return found or str(HOME / usual)


def installed(ai):
    return Path(ai_exe(ai)).is_file()


def get_ai():
    """Who does the work, from the Settings tab: "claude" or "grok"."""
    ai = paths.settings().get("ai")
    return ai if ai in list(AIS) else "claude"


def set_ai(ai):
    paths.save_settings(ai=ai)


def clean_env():
    # PowerShell 7 hands this on, and then Windows PowerShell can't find its own commands. Without it each one uses its default.
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    if getattr(sys, "frozen", False):      # the installed app has its own Python; other programs must not use its parts
        env = {k: v for k, v in env.items() if k not in ("TCL_LIBRARY", "TK_LIBRARY") and not k.startswith("_PYI_")}
    if "CLAUDECODE" in env:  # the launcher itself was started from a Claude session
        env = {k: v for k, v in env.items() if not k.startswith("CLAUDE")}
    return env
