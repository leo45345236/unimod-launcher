"""Pack one of the user's own mods so that they can share it. Nothing here goes online."""
import ctypes, fnmatch, functools, os, re
from pathlib import Path
import agent, core, github, package, paths, switch

# what the mod loader brings or writes itself. It is never packed; people get the loader from its own page.
LOADER_FILES = {"BepInEx": ("BepInEx/core/*", "BepInEx/cache/*", "BepInEx/config/*", "BepInEx/patchers/*", "BepInEx/*.log*", "winhttp.dll",
                            "doorstop_config.ini", ".doorstop_version", "changelog.txt"),
                "MelonLoader": ("MelonLoader/*", "UserData/*", "version.dll", "dobby.dll", "NOTICE.txt")}
LOADER_DLL = {"BepInEx": ("BepInEx/core/BepInEx.dll",),
              "MelonLoader": ("MelonLoader/net6/MelonLoader.dll", "MelonLoader/net472/MelonLoader.dll", "MelonLoader/net35/MelonLoader.dll", "MelonLoader/MelonLoader.dll")}
NOT_SOURCE = agent.SKIP + ("chats", "backup*", "node_modules")
PLAIN = {"user", "admin", "administrator", "owner", "home", "windows", "public", "default", "test", "guest", "player", "games", "gamer", "computer", "laptop", "desktop", "gaming", "gaming-pc"}

REVIEWED = """The user wants to share this mod with other people. Before that, an AI read the package and found this:

{found}

Look at each point. Take out what is private or doesn't belong in the mod, or make the description in the facts file say what
the mod really does. Then rebuild and install the mod. Do not change anything else. Tell the user what you did, and if a
point is wrong, say why."""

CLEAN = """The user wants to share this mod with other people. The launcher found private information in it:

{found}

Take it out and rebuild and install the mod, without changing what the mod does. Never print what you take out. Leave licence
notices of other people's work as they are, in a file of their own named LICENSE. A built .NET DLL usually contains the
path of its .pdb file: build with DebugType set to none, and set PathMap or Deterministic so no path from this PC is
stored. Also replace such paths in the source code and project files with neutral ones. Then search the installed files
and the source for the user name and the other things again, and say whether it is gone."""

FOLDER = """The user wants to share this mod with other people. It needs these files, which are not in the game folder, so it
would not work on another PC:

{found}

Change the mod so it loads them from the folder its DLL is in, put them there, update `files` in the facts file, and
rebuild and install the mod. Do not change what the mod does."""


class Fixable(package.Bad):
    """The AI can put this right. `job` is what to ask it."""
    def __init__(self, text, job):
        super().__init__(text)
        self.job = job


def full_name():
    """The name on the Windows account, or "". """
    text, size = ctypes.create_unicode_buffer(257), ctypes.c_ulong(256)
    return text.value if ctypes.WinDLL("secur32").GetUserNameExW(3, text, ctypes.byref(size)) else ""


@functools.cache
def names():
    """The names of this PC and its user, unless they are ordinary words that every program contains. They stay on this PC."""
    found = [core.HOME.name, os.environ.get("USERNAME", ""), os.environ.get("COMPUTERNAME", ""), full_name()]
    try:                                                # the name and address that Git writes into projects
        text = (core.HOME / ".gitconfig").read_text("utf-8", "replace")
        found += re.findall(r"^\s*(?:name|email)\s*=\s*\"?([^\"\r\n]+?)\"?\s*$", text, re.M | re.I)
    except OSError:
        pass
    return [n for n in dict.fromkeys(found) if len(n) >= 4 and n.lower() not in PLAIN and not n.endswith("@users.noreply.github.com") and n != (github.name() or "")]


def file_version(path):
    """The version Windows shows for a program file, like "5.4.23", or None."""
    dll = ctypes.WinDLL("version")
    size = dll.GetFileVersionInfoSizeW(str(path), None)
    data, value, length = ctypes.create_string_buffer(size or 1), ctypes.POINTER(ctypes.c_uint16)(), ctypes.c_uint()
    if not size or not dll.GetFileVersionInfoW(str(path), 0, size, data) or not dll.VerQueryValueW(data, "\\", ctypes.byref(value), ctypes.byref(length)):
        return None
    return ".".join(str(value[i]) for i in (5, 4, 7, 6))       # dwFileVersionMS and LS, high word first


def game_of(mod):
    games = [g for g in core.find_games() if g.get("appid")]
    files = list(switch.listed(mod).values())
    found = [g for g in games if any(switch.inside(f, g["path"]) for f in files)]
    if len(found) > 1:
        raise package.Bad("This mod has files in more than one game. That can't be shared yet.")
    if not found:
        raise package.Bad("Only mods for games from Steam can be shared for now, and the mod must be installed.")
    return found[0]


def source(folder):
    """{path in the package: bytes} of the mod's source code. The notes and the request stay private."""
    found = {}
    for top, folders, files in os.walk(folder):
        folders[:] = sorted(d for d in folders if not any(fnmatch.fnmatch(d.lower(), s) for s in NOT_SOURCE))
        for name in sorted(files):
            p = Path(top) / name
            rel = "source/" + p.relative_to(folder).as_posix()
            if p.suffix.lower() in (".cs", ".csproj", ".sln", ".props", ".targets") and not p.is_symlink() and p.stat().st_size <= package.MAX_SOURCE:
                found[rel] = p.read_bytes()
        if len(found) > package.MAX_FILES:
            raise package.Bad("The project folder has too many source files.")
    return found


def pack(mod, license, version=1, picture=None):
    """The finished package as bytes, already checked. Raises Bad or Fixable with everything that is in the way."""
    if core.is_off(mod["folder"]) or mod.get("state") == "working" or core.status(mod)[0] != "Installed":
        raise package.Bad("The mod must be finished, installed and enabled.")
    if mod.get("taken"):
        taken = mod["taken"] if isinstance(mod["taken"], list) else [mod["taken"]]
        raise package.Bad(f"This mod has content from {', '.join(map(str, taken))} in it. That belongs to the game's makers, so the mod is only for you and can't be shared.")
    if not isinstance(mod.get("originals"), dict):
        raise Fixable("The launcher doesn't know yet which files belong to this mod.", agent.FACTS)
    if mod["originals"]:
        raise package.Bad("This mod changes the game's own files. Those belong to the game's makers, so it can't be shared.")
    game, folder = game_of(mod), core.expand(mod["folder"])
    root = Path(game["path"])
    loader = next((n for n, dlls in LOADER_DLL.items() if any((root / d).is_file() for d in dlls)), None)
    number = next((v for d in LOADER_DLL.get(loader, ()) if (root / d).is_file() and (v := file_version(root / d))), None)
    if not number:
        raise package.Bad("Only mods that use BepInEx or MelonLoader can be shared for now.")
    outside = [str(core.expand(f)) for f in mod["files"] if switch.inside(core.expand(f), folder)]
    if outside:
        raise Fixable("The mod needs files that are only in your project folder:\n" + "\n".join(outside), FOLDER.format(found="\n".join(outside)))
    files = {}
    for p in switch.listed(mod).values():
        if not switch.inside(p, root):
            raise package.Bad(f"This file is outside the game: {p}")
        rel = Path(os.path.relpath(p, root)).as_posix()
        if switch.rewritten(rel) or any(fnmatch.fnmatch(rel.lower(), x.lower()) for x in LOADER_FILES[loader]):
            continue
        if Path(p).suffix.lower() == ".pdb":           # only for finding errors, and full of private paths
            continue
        if Path(p).stat().st_size > package.MAX_UNPACKED:
            raise package.Bad(f"{rel} is too large.")
        content = Path(p).read_bytes()
        files["game/" + rel] = package.without_notes(content) or content        # pictures go without their hidden notes
    files |= source(folder)
    if picture:
        files[package.PICTURE] = picture
    info = {"id": slug(mod["title"]), "title": mod["title"].strip()[:60], "summary": mod["summary"].strip()[:400], "how": mod["how"].strip()[:600],
            "version": version, "license": license, "game": {"name": game["name"], "appid": game["appid"]}, "loader": {"name": loader, "version": number}}
    data = package.build(info, files)
    leaks = [w for path, d in {**files, "mod.json": repr(info).encode()}.items() for w in package.look(path, d, names()) if " contains " in w]
    if leaks and not any("password" in w for w in leaks):
        raise Fixable("Private information would become public:\n" + "\n".join(leaks), CLEAN.format(found="\n".join(leaks)))
    package.check(data, names())
    return data


def slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48].strip("-") or "mod"
