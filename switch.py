"""Turn a mod off, on again, or delete it.

Off means: copies of the mod's files are kept in the data folder and the files are taken out of the game. state.json there
says how far that got, so a crash halfway can be put right at the next start. A file that another enabled mod also
lists stays in the game."""
import ctypes, hashlib, json, os, shutil
from ctypes import wintypes
from pathlib import Path
import core, paths


class Blocked(RuntimeError):
    """Nothing was changed. The message says why."""


class Unknown(Blocked):
    """The mod's facts are not complete. The AI can write them down."""


def norm(p):
    return os.path.normcase(os.path.abspath(p))


def inside(p, folder):
    p, folder = norm(p), norm(folder)
    return p == folder or p.startswith(folder.rstrip("\\") + "\\")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def put(src, dst):
    """Copy a file so that dst is either the old or the complete new one."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".unimod-tmp")
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            tmp.unlink()


def rewritten(p):
    """Logs and caches: the game makes new ones by itself, so a different one is no reason to stop."""
    p = Path(p)
    return p.suffix.lower() == ".log" or "cache" in [x.lower() for x in p.parent.parts]


def is_disabled(mod):
    return core.is_off(mod["folder"])


def read(store):
    state = core._json(Path(store) / "state.json")
    return state if isinstance(state, dict) else None


def write(store, state):
    tmp = Path(store) / "state.tmp"
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tmp, Path(store) / "state.json")


def listed(mod):
    """The mod's files outside its project folder. A listed folder counts as all files in it."""
    found = {}
    for f in map(core.expand, mod["files"]):
        for p in (x for x in f.rglob("*") if x.is_file()) if f.is_dir() else [f]:
            if not inside(p, core.expand(mod["folder"])):
                found[norm(p)] = str(p)
    return found


def needed(mod):
    """Files that the mod can't work without but that are not its own, like a mod loader that was there before."""
    return listed({"folder": mod["folder"], "files": mod["needs"]}) if isinstance(mod.get("needs"), list) else {}


def others(mod, mods):
    me = norm(core.expand(mod["folder"]))
    return [m for m in mods if norm(core.expand(m["folder"])) != me]


def used(mod, mods):
    """Files that other enabled mods need."""
    return {p for m in others(mod, mods) if not is_disabled(m) for p in {**listed(m), **needed(m)}}


def originals(mod, mods):
    """{game file: backup of the original}, also from the other mods that change the same file."""
    found = {}
    for m in others(mod, mods) + [mod]:
        if isinstance(m.get("originals"), dict):
            found.update({norm(core.expand(k)): str(core.expand(v)) for k, v in m["originals"].items()})
    return found


def programs():
    """The exe of every running program that we may look at."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = wintypes.DWORD, wintypes.BOOL, wintypes.DWORD
    k.QueryFullProcessImageNameW.argtypes = wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    ids, size = (wintypes.DWORD * 8192)(), wintypes.DWORD()
    ctypes.WinDLL("psapi").EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(size))
    found = []
    for pid in ids[:size.value // 4]:
        handle = k.OpenProcess(0x1000, False, pid)
        if handle:
            name, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            if k.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(n)):
                found.append(name.value)
            k.CloseHandle(handle)
    return found


def game_running(mod):
    files = listed(mod)
    folders = [g["path"] for g in core.find_games() if g["name"] == mod.get("target") or any(inside(f, g["path"]) for f in files)]
    return any(inside(p, folder) for p in programs() for folder in folders) if folders else False


def check_drives(mod):
    for f in map(core.expand, mod["files"]):
        if not Path(f.anchor or ".").exists():
            raise Blocked(f"The drive {f.drive} isn't there. Connect it and try again.")


def plan(mod, mods):
    """What turning the mod off would do: (entries to take out, files that stay for other mods). Raises Blocked."""
    check_drives(mod)
    games = [g["path"] for g in core.find_games()]
    for f in map(core.expand, mod["files"]):
        if len(f.parts) < 3 or f.is_dir() and any(inside(g, f) for g in games):
            raise Blocked(f"The mod lists a whole game or drive as its own ({f}). Press Fix so the list gets corrected.")
    files, keep = listed(mod), used(mod, mods)
    if not mod["files"]:
        raise Unknown("This mod has no list of its files yet.")
    if not files:
        raise Blocked("This mod lives in its own folder and has no files in a game, so there is nothing to turn off.")
    there = {n: p for n, p in files.items() if os.path.isfile(p)}
    if not there:
        raise Blocked("None of this mod's files are in the game.")
    if not isinstance(mod.get("originals"), dict):
        raise Unknown("The launcher can't tell which files this mod added and which of the game's own files it changed.")
    backups = originals(mod, mods)
    lost = [Path(p).name for n, p in there.items() if n not in keep and n in backups and not os.path.isfile(backups[n])]
    if lost:
        raise Blocked("The backup of the game's own file is missing for: " + ", ".join(lost[:5])
                      + ". Repair the game in Steam (Properties, Installed Files, Verify) to get the originals back.")
    return [(p, backups.get(n)) for n, p in there.items() if n not in keep], [p for n, p in files.items() if n in keep]


def undo_disable(state, store):
    for e in state["entries"]:
        kept = store / e["file"]
        if kept.is_file() and sha(kept) == e["sha"] and not (os.path.isfile(e["path"]) and sha(e["path"]) == e["sha"]):
            put(kept, e["path"])
    shutil.rmtree(store)


def undo_enable(state, store):
    for e in state["entries"] + state.pop("borrowed", []):
        if os.path.isfile(e["path"]) and sha(e["path"]) == e["sha"] and e["path"] not in state.get("already", []):
            if e["original"]:
                put(store / e["original"], e["path"])
            else:
                os.remove(e["path"])
    state.pop("already", None)
    write(store, {**state, "status": "disabled"})


def disable(mod, mods):
    if is_disabled(mod):
        return
    if game_running(mod):
        raise Blocked("The game is running. Close it first.")
    out, keep = plan(mod, mods)
    store = core.off_dir(mod["folder"])
    if store.exists():                       # only left if recover() could not finish
        raise Blocked("An earlier try is not cleaned up yet. Restart the launcher.")
    state = {"status": "disabling", "title": mod["title"], "entries": [], "kept": keep + [p for n, p in needed(mod).items() if p not in keep]}
    name = "The files"
    try:
        for i, (p, backup) in enumerate(out):
            name = Path(p).name
            e = {"path": p, "file": f"files/{i}/{name}", "sha": sha(p), "original": None}
            put(p, store / e["file"])
            if backup:
                e["original"] = f"originals/{i}/{name}"
                put(backup, store / e["original"])
            if sha(store / e["file"]) != e["sha"]:
                raise OSError("the copy is damaged")
            state["entries"].append(e)
        store.mkdir(parents=True, exist_ok=True)
        write(store, state)
        for e in state["entries"]:
            name = Path(e["path"]).name
            put(store / e["original"], e["path"]) if e["original"] else os.remove(e["path"])
        write(store, {**state, "status": "disabled"})
    except OSError as error:
        if store.exists():
            undo_disable(state, store)
        raise Blocked(f"{name} could not be taken out, so nothing was changed. Is the game or its launcher open? ({error})")


def enable(mod, mods):
    store = core.off_dir(mod["folder"])
    state = read(store)
    if not state:
        return
    if game_running(mod):
        raise Blocked("The game is running. Close it first.")
    keep, todo, already = used(mod, mods), [], []
    for e in state["entries"]:
        p = Path(e["path"])
        if not Path(p.anchor).exists():
            raise Blocked(f"The drive {p.drive} isn't there. Connect it and try again.")
        if p.is_file() and (norm(p) in keep or rewritten(p) and not e["original"]):
            already.append(e["path"])
            continue
        now = sha(p) if p.is_file() else None
        if now == e["sha"]:
            already.append(e["path"])
        elif now != (sha(store / e["original"]) if e["original"] else None):
            raise Blocked(f"{p.name} in the game is not the file that was there before. The game was probably updated. "
                          "Nothing was changed.")
        else:
            todo.append((store / e["file"], e["path"]))
    borrowed = []
    for p in state["kept"]:                  # stayed for another mod, which may have been turned off since
        if not os.path.isfile(p):
            for other in store.parent.glob("*/state.json"):
                e = next((e for e in (read(other.parent) or {}).get("entries", []) if norm(e["path"]) == norm(p)), None)
                if e:
                    borrowed.append({**e, "original": None})
                    todo.append((other.parent / e["file"], p))
                    break
            else:
                raise Blocked(f"{Path(p).name} is missing, and this mod needs it. Nothing was changed.")
    journal = {**state, "status": "enabling", "borrowed": borrowed, "already": already}
    write(store, journal)
    name = "The files"
    try:
        for src, p in todo:
            name = Path(p).name
            put(src, p)
        drop(store)
    except OSError as error:
        undo_enable(journal, store)
        raise Blocked(f"{name} could not be put back, so nothing was changed. ({error})")


def drop(store):
    """Remove a store that is no longer needed. The rename makes it one step."""
    old = store.with_name("old-" + store.name)
    shutil.rmtree(old, ignore_errors=True)
    os.replace(store, old)
    shutil.rmtree(old, ignore_errors=True)


def recover():
    """At the start: put right what a crash left half done. Returns the titles of those mods."""
    done = []
    for store in (paths.DATA / "disabled").glob("*/"):
        state = read(store)
        if store.name.startswith("old-") or not state:      # without state.json nothing was taken out of a game yet
            shutil.rmtree(store, ignore_errors=True)
        elif state["status"] in ("disabling", "enabling"):
            try:
                (undo_disable if state["status"] == "disabling" else undo_enable)(state, store)
                done.append(state["title"])
            except OSError:
                pass                         # the drive or file is not available: try again next time
    return done


def delete(mod, mods, project=False):
    """Take the mod out of the game, its files into the Recycle Bin, and the mod off the list."""
    check_drives(mod)
    folder = core.expand(mod["folder"])
    if project:
        taken = [g["path"] for g in core.find_games()] + [f for m in others(mod, mods) for f in [m["folder"], *m["files"]]]
        if len(folder.parts) < 3 or inside(core.HOME, folder) or norm(folder) == norm(core.HOME / "Desktop") \
                or any(inside(core.expand(t), folder) for t in taken):
            raise Blocked("The project folder also holds a game or another mod, so it can't be deleted from here.")
    if not is_disabled(mod) and any(os.path.isfile(p) for p in listed(mod)):
        if set(listed(mod)) - used(mod, mods):
            disable(mod, mods)
    store = core.off_dir(mod["folder"])
    state = read(store)
    if state:
        for m in others(mod, mods):          # a mod that is off may need a file that only we still have
            theirs, other = core.off_dir(m["folder"]), read(core.off_dir(m["folder"]))
            for e in state["entries"] if other else ():
                if e["path"] in other["kept"] and all(e["path"] != x["path"] for x in other["entries"]):
                    n = f"files/{len(other['entries'])}-{e['sha'][:8]}/{Path(e['path']).name}"
                    put(store / e["file"], theirs / n)
                    other["entries"].append({**e, "file": n, "original": None})
                    other["kept"].remove(e["path"])
                    write(theirs, other)
        recycle(store)
    removed = paths.settings().get("removed")
    paths.save_settings(removed=sorted({*(removed if isinstance(removed, list) else []), norm(folder)}))
    if project and folder.is_dir():
        recycle(folder)


class FileOp(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("func", wintypes.UINT), ("src", ctypes.c_void_p), ("dst", ctypes.c_void_p),
                ("flags", wintypes.WORD), ("aborted", wintypes.BOOL), ("names", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]


def recycle(path):
    """Move a file or folder to the Recycle Bin. Windows asks if it would be deleted for good instead."""
    text = ctypes.create_unicode_buffer(str(Path(path).resolve()) + "\0")
    # delete; allow undo, no confirmation, no progress window, but warn before deleting for good
    op = FileOp(None, 3, ctypes.addressof(text), None, 0x40 | 0x10 | 0x4 | 0x4000, False, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) or op.aborted or Path(path).exists():
        raise Blocked(f"{path} could not be moved to the Recycle Bin.")
