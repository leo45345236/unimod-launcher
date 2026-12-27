"""Mods from other people: the list, installing, updating. Nothing from a package is run here.

A new mod is first put down like one that is turned off, and then turned on with switch.enable(). So installing has the
same promises: all or nothing, never over other files, and put right after a crash."""
import datetime, hashlib, io, json, os, re, struct, urllib.error, urllib.parse, urllib.request, zipfile
from pathlib import Path
import core, package, paths, picture, share, switch, version

BASE = f"https://raw.githubusercontent.com/{version.MODS}/main/"
GET = "https://github.com/{0}/releases/download/{1}/{2}"
# the mod loaders come from their own makers, in exactly these versions: {name: (version, {bits: (address, SHA-256)})}
LOADERS = {
    "BepInEx": ("5.4.23.6", {
        64: (GET.format("BepInEx/BepInEx", "v5.4.23.6", "BepInEx_win_x64_5.4.23.6.zip"), "6c57a714a892efb4e9e1fef63d608a3391f30ec984031c465404e4ee381a0755"),
        32: (GET.format("BepInEx/BepInEx", "v5.4.23.6", "BepInEx_win_x86_5.4.23.6.zip"), "a4024dafaca5d3784097e34b3c2921415030c0b461e52f30053ed8914be9622d")}),
    "MelonLoader": ("0.7.3", {
        64: (GET.format("LavaGang/MelonLoader", "v0.7.3", "MelonLoader.x64.zip"), "5b2b2f3d1cd42b59ec886c5bdc2663edae87a0097a4f4a8f58c0965a99dda416"),
        32: (GET.format("LavaGang/MelonLoader", "v0.7.3", "MelonLoader.x86.zip"), "f389672bc234ed134b878492f057527e7029b9022936bbf99ecd43d0d55f51c3")})}
LOADER_PAGES = {"BepInEx": "https://github.com/BepInEx/BepInEx/releases", "MelonLoader": "https://github.com/LavaGang/MelonLoader/releases"}
# parts of a loader that was there already. The mod needs them, but they are not its own, so turning it off leaves them alone
PARTS = {"BepInEx": ("BepInEx/core", "winhttp.dll", "doorstop_config.ini", ".doorstop_version"),
         "MelonLoader": ("MelonLoader/net6", "MelonLoader/net35", "MelonLoader/net472", "MelonLoader/Dependencies/CompatibilityLayers", "MelonLoader/Dependencies/MonoBleedingEdgePatches",
                         "MelonLoader/Dependencies/NetStandardPatches", "MelonLoader/Dependencies/SupportModules", "version.dll")}


class Offline(RuntimeError):
    pass


def get(url, most):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "UnimodLauncher"}), timeout=30) as answer:
            data = answer.read(most + 1)
    except urllib.error.HTTPError as e:
        raise Offline("This isn't online (any more)." if e.code == 404 else f"GitHub answered with error {e.code}. Try again later.") from e
    except OSError as e:
        raise Offline("GitHub can't be reached. Check your internet connection.") from e
    if len(data) > most:
        raise Offline("The download is larger than expected, so it was stopped.")
    return data


def good(m):
    """Whether an entry of the list has everything in the right form."""
    return isinstance(m, dict) and not package.check_info({**m, "format": 1}) and package.text_ok(m.get("owner"), 60) and package.text_ok(m.get("approved"), 20) \
        and isinstance(m.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", m["sha256"]) is not None and all(isinstance(m.get(k), list) and all(isinstance(x, str) for x in m[k]) for k in ("files", "hints"))


def fetch():
    """(mods, {id: newest version that was pulled}) from the list. Takes a moment: call it on a worker thread."""
    try:
        found = json.loads(get(BASE + "index.json", 20 * package.MB))
        if found["format"] != 1:
            raise Offline("The list has a new form. Get the newest version of Unimod Launcher.")
        pulled = {p["id"]: p["version"] for p in found["pulled"] if isinstance(p["id"], str) and isinstance(p["version"], int)
                  and not p.get("by_author")}         # nothing is wrong with a mod that its author took back
        return [m for m in found["mods"] if good(m)], pulled
    except (ValueError, KeyError, TypeError) as e:
        raise Offline("The list can't be read right now. Try again later.") from e


def download(entry):
    """The package of a mod, checked again on this PC."""
    data = get(BASE + f"mods/{entry['id']}/{entry['version']}.zip", package.MAX_ZIP)
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise package.Bad("The file is not the one that was approved, so it is not used.")
    info = package.check(data)[1]
    if any(info[k] != entry[k] for k in ("id", "version", "game", "loader")):
        raise package.Bad("The file doesn't fit its entry in the list, so it is not used.")
    return data


def picture_of(entry):
    """The picture of a mod as an image, or None. Kept on this PC, so it is only loaded once."""
    sha = entry.get("picture")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
        return None
    file = paths.DATA / "pictures" / f"{sha}.jpg"
    try:
        data = file.read_bytes()
    except OSError:
        data = b""
    if hashlib.sha256(data).hexdigest() != sha:
        data = get(BASE + f"mods/{entry['id']}/{entry['version']}.jpg", package.MAX_PICTURE)
        if hashlib.sha256(data).hexdigest() != sha:
            return None
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
    return picture.read(data)


def installed(entry, mods):
    """The mod in the library that came from this entry, or None."""
    return next((m for m in mods if isinstance(m.get("community"), dict) and m["community"].get("id") == entry["id"]), None)


def number(text):
    return tuple(int(x) for x in text.split("."))


def pulled_mods(mods, pulled):
    return [m for m in mods if isinstance(m.get("community"), dict) and m["community"].get("version", 0) <= pulled.get(m["community"].get("id"), -1)]


def bits(root):
    """32 or 64, from the game's own program."""
    found = set()
    for f in [root / "UnityPlayer.dll"] if (root / "UnityPlayer.dll").is_file() else [p for p in root.glob("*.exe") if "crash" not in p.name.lower()]:
        with open(f, "rb") as p:
            head = p.read(4096)
        try:
            found.add({0x8664: 64, 0x14C: 32}.get(struct.unpack_from("<H", head, struct.unpack_from("<I", head, 0x3C)[0] + 4)[0]))
        except struct.error:
            pass
    if len(found) != 1 or None in found:
        raise switch.Blocked("The launcher can't tell which mod loader fits this game. Install it yourself first.")
    return found.pop()


def loader_there(root, name):
    """The version of the mod loader in the game, "" if it can't be read, or None if there is none."""
    dll = next((root / d for d in share.LOADER_DLL[name] if (root / d).is_file()), None)
    return dll and (share.file_version(dll) or "")


def plan(entry):
    """What installing means here: {root, loader: None or its version, note}. Raises Blocked when it can't work."""
    game = next((g for g in core.find_games() if g.get("appid") == entry["game"]["appid"]), None)
    if not game:
        raise switch.Blocked(f"{entry['game']['name']} isn't installed on this PC.")
    root, name, wants = Path(game["path"]), entry["loader"]["name"], entry["loader"]["version"]
    there = loader_there(root, name)
    if there is not None:
        old = there and number(there)[:3] < number(wants)[:3]
        return {"root": root, "loader": None, "note": f"This mod was made with {name} {wants}. Your game has the older version {there}, so it may not work." if old else ""}
    other = next((n for n in LOADERS if n != name and loader_there(root, n) is not None), None)
    if other:
        raise switch.Blocked(f"This mod needs {name}, but the game already has {other}. Both together often break a game, so this can't be done from here.")
    ours = LOADERS[name][0]
    if number(ours)[:2] != number(wants)[:2] or number(ours)[:3] < number(wants)[:3]:
        raise switch.Blocked(f"This mod needs {name} {wants}. The launcher can only add version {ours}. Get the right one from {LOADER_PAGES[name]}, put it into the game, and try again.")
    return {"root": root, "loader": ours, "note": ""}


def loader_files(name, root):
    """{path in the game: bytes} of the mod loader from its maker's page."""
    url, sha = LOADERS[name][1][bits(root)]
    data = get(url, 60 * package.MB)
    if hashlib.sha256(data).hexdigest() != sha:
        raise switch.Blocked(f"The download of {name} is not the known file, so it is not used.")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {e.filename: z.read(e) for e in z.infolist() if not e.is_dir()}


def put_down(store, root, files, first=0):
    """Write files into the store of a mod that is off. Returns its entries."""
    entries = []
    for i, (path, data) in enumerate(sorted(files.items()), first):
        e = {"path": str(root / path), "file": f"files/{i}/{Path(path).name}", "sha": hashlib.sha256(data).hexdigest(), "original": None}
        (store / e["file"]).parent.mkdir(parents=True, exist_ok=True)
        (store / e["file"]).write_bytes(data)
        entries.append(e)
    return entries


def no_strangers(entries, mine=()):
    """Stop when another file is in the way."""
    for e in entries:
        p = Path(e["path"])
        if p.exists() and switch.norm(p) not in mine and not (p.is_file() and switch.sha(p) == e["sha"]):
            raise switch.Blocked(f"{p.name} is already in the game and comes from somewhere else. Nothing was changed.")


def write_project(folder, entry, info, files, own, needs):
    """The mod's folder: its source, a note, and the facts the library shows."""
    for path, data in files.items():
        if path.startswith("source/"):
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_bytes(data)
    (folder / "MODLOG.md").write_text(f"# {info['title']}\n\nMade by {entry['owner']} and installed from the Community tab: version {info['version']}, license: {info['license']}.\n"
                                      "The source code in `source` was written by someone else.\n", "utf-8")
    tmp = folder / "modapp.tmp"
    tmp.write_text(json.dumps({"title": info["title"], "summary": info["summary"], "how": info["how"], "games": [entry["game_here"]], "target": entry["game_here"], "appid": info["game"]["appid"],
                               "date": datetime.date.today().isoformat(), "state": "done", "changes": [f"Installed from the Community tab, made by {entry['owner']}"], "files": own, "originals": {},
                               "needs": needs, "play": [{"label": "Play", "steam": info["game"]["appid"]}], "notes": "MODLOG.md",
                               "community": {"id": entry["id"], "version": info["version"], "owner": entry["owner"]}}, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tmp, folder / "modapp.json")


def named(entry, root):
    """The entry with the game's name as this PC knows it."""
    return {**entry, "game_here": next((g["name"] for g in core.find_games() if switch.norm(g["path"]) == switch.norm(root)), entry["game"]["name"])}


def split(data):
    files, info = package.read(data)
    return {p.removeprefix("game/"): d for p, d in files.items() if p.startswith("game/")}, files, info


def install(entry, data, mods):
    """Put a downloaded mod into the game. Raises Blocked, and then nothing was changed."""
    if installed(entry, mods):
        raise switch.Blocked("This mod is already in your library.")
    how = plan(entry)
    root, name = how["root"], entry["loader"]["name"]
    game, files, info = split(data)
    if how["loader"]:
        game = {**loader_files(name, root), **game}
    needs = [] if how["loader"] else [str(root / p) for p in PARTS[name] if (root / p).exists()]
    folder = core.new_folder(core.PROJECTS, f"community-{entry['id']}")
    store, own = core.off_dir(folder), [str(root / p) for p in sorted(game)]
    mod = {"title": info["title"], "folder": str(folder), "games": [], "target": named(entry, root)["game_here"], "files": own, "needs": needs}
    if switch.game_running(mod):
        raise switch.Blocked("The game is running. Close it first.")
    try:
        entries = put_down(store, root, game)
        no_strangers(entries)
        switch.write(store, {"status": "disabled", "title": info["title"], "entries": entries, "kept": list(switch.needed(mod).values())})
        folder.mkdir(parents=True)
        write_project(folder, named(entry, root), info, files, own, needs)
        switch.enable(mod, mods)
    except Exception as e:
        for made in (store, folder):             # both are new and only hold what was written above
            switch.shutil.rmtree(made, ignore_errors=True)
        if isinstance(e, OSError):
            raise switch.Blocked(f"The mod could not be saved, so nothing was changed. ({e})") from e
        raise
    return folder


def update(entry, data, mods):
    """Replace an installed mod with a newer version. If that fails, the old one is put back."""
    mod = installed(entry, mods)
    if not mod or mod["community"]["version"] >= entry["version"]:
        raise switch.Blocked("There is nothing to update.")
    root = plan(entry)["root"]
    was_off = switch.is_disabled(mod)
    game, files, info = split(data)
    folder, store = core.expand(mod["folder"]), core.off_dir(mod["folder"])
    if not was_off:
        switch.disable(mod, mods)
    before = switch.read(store)
    loader = [e for e in before["entries"] if loader_part(e["path"], root, entry["loader"]["name"])]       # stays as it is
    facts = (folder / "modapp.json").read_bytes()
    source, old = folder / "source", folder / f"source-version-{mod['community']['version']}"
    try:
        if source.is_dir() and not old.exists():         # the user's AI may have changed something in it, so it is kept
            os.replace(source, old)
        fresh = put_down(store, root, game, first=10_000 * info["version"])
        no_strangers(fresh)
        own = [e["path"] for e in loader + fresh]
        switch.write(store, {**before, "title": info["title"], "entries": loader + fresh})
        write_project(folder, named(entry, root), info, files, own, mod.get("needs") or [])
        if not was_off:
            switch.enable({**mod, "files": own}, mods)
    except Exception as e:
        switch.write(store, before)
        (folder / "modapp.json").write_bytes(facts)
        if old.is_dir():
            switch.shutil.rmtree(source, ignore_errors=True)
            os.replace(old, source)
        if not was_off:
            switch.enable(mod, mods)
        raise switch.Blocked(f"The update didn't work, so you still have the old version. ({e})") from e


def loader_part(path, root, name):
    rel = Path(os.path.relpath(path, root)).as_posix()
    return not rel.startswith(package.LOADERS[name])
